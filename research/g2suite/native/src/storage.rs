//! Disposable common P03 adapter. Atomic DB batches reference synced pack bytes.
use anyhow::{bail,ensure,Context,Result};
use rocksdb::{BlockBasedOptions,Cache,ColumnFamilyDescriptor,DBCompressionType,Direction,IteratorMode,Options,WriteBatch,WriteBufferManager,WriteOptions,DB};
use rusqlite::{params,Connection,OptionalExtension};
use serde_json::{json,Value};
use sha2::{Digest,Sha256};
use std::{collections::BTreeMap,fs::{self,File,OpenOptions},io::Write,path::{Path,PathBuf}};

pub const CF:[&str;4]=["records","edges","waits","bindings"];
pub type Row=(Vec<u8>,Vec<u8>);
pub type Change=(usize,Vec<u8>,Option<Vec<u8>>);
pub enum Backend { Sql(Connection), Rocks {db:DB,cache:Cache,manager:WriteBufferManager}, Ram(BTreeMap<(usize,Vec<u8>),Vec<u8>>) }
pub struct Store { pub backend:Backend,pub dir:PathBuf,pack:File,lifetime:File,pub generation:u32,pub pack_bytes:u64,pub pack_read_bytes:u64,pub logical_bytes:u64,pub commits:u64,pub quota:u64,pub budget:u64 }

pub fn fault(name:&str) {if std::env::var("PBE_FAULT").ok().as_deref()==Some(name){std::process::exit(86)}}
fn key_sql(cf:usize)->Result<&'static str>{CF.get(cf).copied().context("invalid column family")}
impl Backend {
 pub fn open(kind:&str,path:&Path,budget:u64)->Result<Self>{
  ensure!(budget>=32<<20,"profile below 32 MiB");let cache=(budget/2) as usize;
  Ok(match kind {
   "sqlite"=>{let db=Connection::open(path.join("index.db"))?;
    db.execute_batch(&format!("PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA mmap_size=0; PRAGMA temp_store=FILE; PRAGMA cache_size=-{}; PRAGMA wal_autocheckpoint=1024; PRAGMA busy_timeout=10000;",cache/1024))?;
    for cf in CF{db.execute_batch(&format!("CREATE TABLE IF NOT EXISTS {cf}(k BLOB PRIMARY KEY,v BLOB NOT NULL) WITHOUT ROWID"))?;}Self::Sql(db)},
   "rocks"=>{let cache=Cache::new_lru_cache(cache);let manager=WriteBufferManager::new_write_buffer_manager_with_cache((budget/4) as usize,true,cache.clone());
    let mut opt=Options::default();opt.create_if_missing(true);opt.create_missing_column_families(true);opt.set_compression_type(DBCompressionType::None);
    opt.set_max_open_files(64);opt.set_max_background_jobs(2);opt.set_max_total_wal_size(budget/8);opt.set_write_buffer_size((budget/16) as usize);opt.set_max_write_buffer_number(2);opt.set_write_buffer_manager(&manager);
    let mut table=BlockBasedOptions::default();table.set_block_cache(&cache);table.set_cache_index_and_filter_blocks(true);
    if std::env::var("PBE_ROCKS_BLOOM").ok().as_deref()==Some("1"){table.set_bloom_filter(10.0,false);table.set_partition_filters(true);table.set_index_type(rocksdb::BlockBasedIndexType::TwoLevelIndexSearch);table.set_pin_l0_filter_and_index_blocks_in_cache(false);}
    opt.set_block_based_table_factory(&table);
    let cfs=CF.iter().map(|name|ColumnFamilyDescriptor::new(*name,opt.clone()));
    let db=DB::open_cf_descriptors(&opt,path.join("index.rocks"),cfs)?;Self::Rocks{db,cache,manager}},
   "ram"=>Self::Ram(BTreeMap::new()),other=>bail!("unknown backend {other}")})
 }
 pub fn get(&self,cf:usize,key:&[u8])->Result<Option<Vec<u8>>>{Ok(match self {
  Self::Sql(db)=>db.prepare_cached(&format!("SELECT v FROM {} WHERE k=?",key_sql(cf)?))?.query_row([key],|r|r.get(0)).optional()?,
  Self::Rocks{db,..}=>db.get_cf(db.cf_handle(key_sql(cf)?).unwrap(),key)?,
  Self::Ram(map)=>map.get(&(cf,key.to_vec())).cloned()})}
 pub fn apply(&mut self,rows:&[Change])->Result<()> {
  match self{
   Self::Sql(db)=>{let tx=db.transaction()?;for(cf,key,value)in rows{let name=key_sql(*cf)?;match value{Some(v)=>{tx.prepare_cached(&format!("INSERT INTO {name}(k,v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v"))?.execute(params![key,v])?;},None=>{tx.prepare_cached(&format!("DELETE FROM {name} WHERE k=?"))?.execute([key])?;}}}fault("before_index_commit");tx.commit()?;},
   Self::Rocks{db,..}=>{let mut b=WriteBatch::default();for(cf,key,value)in rows{let handle=db.cf_handle(key_sql(*cf)?).unwrap();match value{Some(v)=>b.put_cf(handle,key,v),None=>b.delete_cf(handle,key)}}let mut w=WriteOptions::default();w.set_sync(true);w.disable_wal(false);fault("before_index_commit");db.write_opt(b,&w)?;},
   Self::Ram(map)=>for(cf,key,value)in rows{match value{Some(v)=>{map.insert((*cf,key.clone()),v.clone());},None=>{map.remove(&(*cf,key.clone()));}}}
  }fault("after_index_commit");Ok(())
 }
 pub fn range(&self,cf:usize,start:&[u8],limit:usize)->Result<Vec<Row>>{
  ensure!(limit<=4096,"range window too large");let mut out=Vec::new();match self{
   Self::Sql(db)=>{let mut q=db.prepare_cached(&format!("SELECT k,v FROM {} WHERE k>=? ORDER BY k LIMIT ?",key_sql(cf)?))?;let mut rows=q.query(params![start,limit as i64])?;while let Some(r)=rows.next()?{out.push((r.get(0)?,r.get(1)?));}},
   Self::Rocks{db,..}=>{for row in db.iterator_cf(db.cf_handle(key_sql(cf)?).unwrap(),IteratorMode::From(start,Direction::Forward)).take(limit){let(k,v)=row?;out.push((k.to_vec(),v.to_vec()));}},
   Self::Ram(map)=>{for((family,k),v)in map.range((cf,start.to_vec())..){if *family!=cf||out.len()==limit{break;}out.push((k.clone(),v.clone()));}}
  }Ok(out)
 }
 pub fn compact(&self)->Result<()>{match self{Self::Sql(db)=>db.execute_batch("PRAGMA wal_checkpoint(TRUNCATE); VACUUM;")?,Self::Rocks{db,..}=>{for name in CF{let cf=db.cf_handle(name).unwrap();db.flush_cf(cf)?;
   if std::env::var("PBE_ROCKS_BLOOM").ok().as_deref()==Some("1"){let mut options=rocksdb::CompactOptions::default();options.set_bottommost_level_compaction(rocksdb::BottommostLevelCompaction::Force);db.compact_range_cf_opt(cf,None::<&[u8]>,None::<&[u8]>,&options);}else{db.compact_range_cf(cf,None::<&[u8]>,None::<&[u8]>);}
  }},Self::Ram(_)=>{}}Ok(())}
 pub fn memory(&self)->Result<Value>{Ok(match self{
  Self::Sql(db)=>{let(mut cache,mut peak)=(0,0);unsafe{rusqlite::ffi::sqlite3_db_status(db.handle(),rusqlite::ffi::SQLITE_DBSTATUS_CACHE_USED,&mut cache,&mut peak,0);}
   json!({"sqlite_used":unsafe{rusqlite::ffi::sqlite3_memory_used()},"sqlite_peak":unsafe{rusqlite::ffi::sqlite3_memory_highwater(0)},"cache_used":cache})},
  Self::Rocks{db,cache,manager}=>{let mut readers=0;let mut tables=0;for name in CF{let cf=db.cf_handle(name).unwrap();readers+=db.property_int_value_cf(cf,"rocksdb.estimate-table-readers-mem")?.unwrap_or(0);tables+=db.property_int_value_cf(cf,"rocksdb.cur-size-all-mem-tables")?.unwrap_or(0);}json!({"cache_including_memtable_charge":cache.get_usage(),"cache_pinned":cache.get_pinned_usage(),"write_buffer_manager":manager.get_usage(),"memtables":tables,"table_readers":readers,"scope":"overlapping native estimates, RSS authoritative for omitted C++/allocator overhead"})},
  Self::Ram(m)=>json!({"entries":m.len(),"scope":"RAM oracle; no budget claim"})})}
}
impl Store{
 pub fn open(kind:&str,dir:&Path,budget:u64,quota:u64)->Result<Self>{
  fs::create_dir_all(dir)?;let lifetime=OpenOptions::new().create(true).read(true).write(true).truncate(false).open(dir.join("gc.lock"))?;fs2::FileExt::lock_shared(&lifetime)?;
  let backend=Backend::open(kind,dir,budget)?;
  let generation=backend.get(3,b"active-pack")?.map(|v|u32::from_le_bytes(v.try_into().unwrap())).unwrap_or(0);
  let pack=OpenOptions::new().create(true).append(true).read(true).open(dir.join(format!("pack-{generation:08}.dat")))?;
  pack.sync_all()?;let pack_bytes=pack.metadata()?.len();Ok(Self{backend,dir:dir.into(),pack,lifetime,generation,pack_bytes,pack_read_bytes:0,logical_bytes:0,commits:0,quota,budget})
 }
 pub fn publish(&mut self,rows:&[Row],extra:&[Change])->Result<()> {
  ensure!(rows.len()<=4096&&extra.len()<=8192,"atomic batch too large");
  let bytes:u64=rows.iter().map(|(_,v)|v.len()as u64).sum();ensure!(bytes<=self.budget/8,"ResourceExhausted: atomic batch exceeds budget window");
  ensure!(self.pack_bytes.checked_add(bytes).is_some_and(|n|n<=self.quota),"ResourceExhausted: pack quota");
  let mut changes=Vec::with_capacity(rows.len()+extra.len());let mut packed=Vec::with_capacity(bytes as usize);
  for(k,v)in rows{ensure!(v.len()<=1<<20,"ResourceExhausted: use chunked value");let digest=Sha256::digest(v);let mut location=Vec::with_capacity(48);
   location.extend(self.generation.to_le_bytes());location.extend(self.pack_bytes.to_le_bytes());location.extend((v.len()as u32).to_le_bytes());location.extend(digest);
   packed.extend_from_slice(v);self.pack_bytes+=v.len()as u64;self.logical_bytes+=k.len()as u64+v.len()as u64;changes.push((0,k.clone(),Some(location)));
  }self.pack.write_all(&packed)?;fault("after_pack_write");self.pack.sync_all()?;fault("after_pack_sync");changes.extend_from_slice(extra);self.backend.apply(&changes)?;self.commits+=1;Ok(())
 }
 pub fn read_location(&mut self,loc:&[u8])->Result<Vec<u8>>{
  ensure!(loc.len()==48,"Corrupt: locator size");let generation=u32::from_le_bytes(loc[..4].try_into()?);let off=u64::from_le_bytes(loc[4..12].try_into()?);let len=u32::from_le_bytes(loc[12..16].try_into()?)as usize;
  ensure!(len<=1<<20,"Corrupt: locator oversized");let other;
  let file=if generation==self.generation{&self.pack}else{other=File::open(self.dir.join(format!("pack-{generation:08}.dat"))).context("Unavailable: pack")?;&other};
  // Exact reads prove bounds for nonempty records without per-record metadata.
  // Empty records still need an EOF check; never cache length across publishers.
  let end=off.checked_add(len as u64).context("Corrupt: pack bounds overflow")?;
  if len==0{ensure!(end<=file.metadata()?.len(),"Corrupt: pack bounds");}
  let mut value=vec![0;len];let mut done=0;while done<len{
   #[cfg(windows)] let n={use std::os::windows::fs::FileExt;file.seek_read(&mut value[done..],off+done as u64)?};
   #[cfg(unix)] let n={use std::os::unix::fs::FileExt;file.read_at(&mut value[done..],off+done as u64)?};
   ensure!(n>0,"Corrupt: pack bounds (short read)");done+=n;
  }self.pack_read_bytes+=len as u64;
  ensure!(&Sha256::digest(&value)[..]==&loc[16..],"Corrupt: pack checksum");Ok(value)
 }
 pub fn get(&mut self,key:&[u8])->Result<Option<Vec<u8>>>{match self.backend.get(0,key)?{Some(loc)=>Ok(Some(self.read_location(&loc)?)),None=>Ok(None)}}
 pub fn stats(&self)->Result<Value>{Ok(json!({"memory":self.backend.memory()?,"pack_written_bytes":self.pack_bytes,"pack_read_bytes":self.pack_read_bytes,"logical_canonical_bytes":self.logical_bytes,"commits":self.commits,"generation":self.generation}))}
 pub fn gc(&mut self)->Result<Value>{
  fs2::FileExt::unlock(&self.lifetime)?;
  if fs2::FileExt::try_lock_exclusive(&self.lifetime).is_err(){fs2::FileExt::lock_shared(&self.lifetime)?;return Ok(json!({"pinned":true,"removed":0}));}
  let operation=(||->Result<Value>{let mut used=std::collections::BTreeSet::new();used.insert(self.generation);let mut cursor=Vec::new();let mut scanned=0;
   loop{let rows=self.backend.range(0,&cursor,1024)?;if rows.is_empty(){break;}for(_,v)in &rows{ensure!(v.len()==48,"corrupt locator during GC");used.insert(u32::from_le_bytes(v[..4].try_into()?));}scanned+=rows.len();cursor=rows.last().unwrap().0.clone();cursor.push(0);}
   let mut removed=0;let mut reclaimed=0;for entry in fs::read_dir(&self.dir)?{let entry=entry?;let name=entry.file_name().to_string_lossy().to_string();if let Some(g)=name.strip_prefix("pack-").and_then(|s|s.strip_suffix(".dat")).and_then(|s|s.parse::<u32>().ok()){if !used.contains(&g){reclaimed+=entry.metadata()?.len();fs::remove_file(entry.path())?;removed+=1;}}}
   Ok(json!({"pinned":false,"removed":removed,"reclaimed_bytes":reclaimed,"scanned":scanned}))})();
  fs2::FileExt::unlock(&self.lifetime)?;fs2::FileExt::lock_shared(&self.lifetime)?;operation
 }
 // Single-writer relocation preserves old packs. Reclamation requires a separate
 // lifetime proof and is deliberately never inferred from completing this scan.
 pub fn relocate(&mut self)->Result<Value>{
  let old=self.generation;self.generation+=1;while self.dir.join(format!("pack-{:08}.dat",self.generation)).exists(){self.generation+=1;}
  self.pack=OpenOptions::new().create_new(true).append(true).read(true).open(self.dir.join(format!("pack-{:08}.dat",self.generation)))?;self.pack_bytes=0;
  let mut cursor=Vec::new();let mut count=0;let window=self.budget/16;let mut peak_batch_bytes=0;
  loop{let entries=self.backend.range(0,&cursor,128)?;if entries.is_empty(){break;}let mut rows=Vec::with_capacity(entries.len());let mut bytes=0;
   for(k,loc)in &entries{ensure!(loc.len()==48,"Corrupt: locator size");let size=u32::from_le_bytes(loc[12..16].try_into()?)as u64;ensure!(size<=1<<20&&size<=window,"ResourceExhausted: relocation record exceeds byte window");
    if bytes+size>window{self.publish(&rows,&[])?;count+=rows.len();rows.clear();bytes=0;fault("during_relocation");}
    rows.push((k.clone(),self.read_location(loc)?));bytes+=size;peak_batch_bytes=peak_batch_bytes.max(bytes);
   }if !rows.is_empty(){self.publish(&rows,&[])?;count+=rows.len();fault("during_relocation");}cursor=entries.last().unwrap().0.clone();cursor.push(0);
  }
  self.backend.apply(&[(3,b"active-pack".to_vec(),Some(self.generation.to_le_bytes().to_vec()))])?;
  Ok(json!({"moved":count,"old_generation":old,"generation":self.generation,"old_pack_retained":true,"peak_batch_bytes":peak_batch_bytes,"batch_window_bytes":window}))
 }
}
pub fn key(id:u64)->Vec<u8>{id.to_be_bytes().to_vec()}
pub fn payload(id:u64,size:usize,version:u64)->Vec<u8>{let mut out=vec![0u8;size.max(32)];out[..8].copy_from_slice(&id.to_le_bytes());out[8..16].copy_from_slice(&version.to_le_bytes());for(i,b)in out[16..].iter_mut().enumerate(){*b=(id.wrapping_mul(37).wrapping_add(i as u64).wrapping_add(version*11)%251)as u8;}out}
