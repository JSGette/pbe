// Included in storage's module to reuse its private pack/lifetime ownership.
pub const META_RESERVE:u64=8<<20;
const END:&[u8]=b"quota-end";
const MOVING:&[u8]=b"quota-relocation";

impl Store {
 pub fn quota_configure(&self)->Result<()> {
  let Backend::Sql(db)=&self.backend else{bail!("quota candidate requires SQLite")};
  db.execute_batch("PRAGMA cache_spill=OFF; PRAGMA wal_autocheckpoint=0; PRAGMA temp_store=MEMORY; PRAGMA cache_size=-8192; PRAGMA busy_timeout=0;")?;
  let mode:String=db.query_row("PRAGMA journal_mode",[],|r|r.get(0))?;ensure!(mode=="wal","quota requires WAL");
  let spill:i64=db.query_row("PRAGMA cache_spill",[],|r|r.get(0))?;ensure!(spill==0,"spill must be disabled");
  let page:i64=db.query_row("PRAGMA page_size",[],|r|r.get(0))?;ensure!(page==4096,"unexpected SQLite page size");
  let max:i64=db.query_row("PRAGMA max_page_count=512",[],|r|r.get(0))?;ensure!(max==512,"index already exceeds quota arena");Ok(())
 }
 pub fn quota_checkpoint(&self)->Result<()> {
  let Backend::Sql(db)=&self.backend else{bail!("SQLite required")};
  let(busy,log,done):(i64,i64,i64)=db.query_row("PRAGMA wal_checkpoint(TRUNCATE)",[],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?)))?;
  ensure!(busy==0&&log<=0&&done<=0,"Backpressure: checkpoint busy");Ok(())
 }
 pub fn quota_inventory(&self,total:u64)->Result<Value>{
  let(mut packs,mut metadata,mut count)=(0u64,0u64,0);let mut files=BTreeMap::new();
  for item in fs::read_dir(&self.dir)?{let e=item?;ensure!(e.file_type()?.is_file(),"unexpected non-regular quota entry");
   let name=e.file_name().to_string_lossy().to_string();let bytes=e.metadata()?.len();
   if name.starts_with("pack-")&&name.ends_with(".dat"){packs=packs.checked_add(bytes).context("pack sum overflow")?;count+=1;}
   else{ensure!(matches!(name.as_str(),"index.db"|"index.db-wal"|"index.db-shm"|"index.db-journal"|"gc.lock"|"writer.lock"|"quota.json"),"unexpected quota entry");metadata=metadata.checked_add(bytes).context("metadata sum overflow")?;}
   files.insert(name,bytes);
  }
  ensure!(count<=256,"Backpressure: pack count limit");ensure!(metadata<=META_RESERVE,"metadata envelope exceeded");
  ensure!(packs.checked_add(META_RESERVE).is_some_and(|v|v<=total),"quota envelope exceeded");
  Ok(json!({"pack_bytes":packs,"metadata_bytes":metadata,"owned_file_bytes":packs+metadata,"charged_bytes":packs+META_RESERVE,"quota":total,"files":files}))
 }
 pub fn quota_pending(&self)->Result<bool>{Ok(self.backend.get(3,MOVING)?.is_some())}
 pub fn quota_admit(&self,total:u64,bytes:u64,maintenance:bool)->Result<Value>{
  ensure!(total>=16<<20&&total<=1<<30&&total%(1<<20)==0,"invalid quota");
  let info=self.quota_inventory(total)?;let cap=if maintenance{total-META_RESERVE}else{(total-META_RESERVE)/2};
  ensure!(info["pack_bytes"].as_u64().unwrap().checked_add(bytes).is_some_and(|n|n<=cap),"Backpressure: total pack capacity");Ok(info)
 }
 pub fn quota_recover(&mut self,total:u64)->Result<Value>{
  let end=self.backend.get(3,END)?.map(|v|->Result<u64>{Ok(u64::from_le_bytes(v.try_into().map_err(|_|anyhow::anyhow!("bad quota watermark"))?))}).transpose()?.unwrap_or(0);
  let before=self.pack.metadata()?.len();ensure!(before>=end,"Corrupt: committed pack truncated");
  if before>end{
   // Windows append-only handles cannot SetEndOfFile. The writer lock owns
   // recovery; a separate write handle trims only never-committed tail bytes.
   let recovery=OpenOptions::new().write(true).open(self.dir.join(format!("pack-{:08}.dat",self.generation)))?;
   recovery.set_len(end)?;recovery.sync_all()?;
  }self.pack_bytes=end;
  if let Some(g)=self.backend.get(3,MOVING)?{ensure!(g==self.generation.to_le_bytes(),"inconsistent relocation marker");}
  let inventory=self.quota_inventory(total)?;Ok(json!({"trimmed_uncommitted_bytes":before-end,"inventory":inventory}))
 }
 pub fn quota_publish(&mut self,rows:&[Row],total:u64,maintenance:bool)->Result<Value>{
  let bytes=rows.iter().try_fold(0u64,|sum,(_,v)|sum.checked_add(v.len()as u64).context("batch overflow"))?;
  self.quota_admit(total,bytes,maintenance)?;self.quota_checkpoint()?;
  let end=self.pack_bytes.checked_add(bytes).context("end overflow")?;
  self.publish(rows,&[(3,END.to_vec(),Some(end.to_le_bytes().to_vec()))])?;
  self.quota_inventory(total)
 }
 pub fn quota_delete(&mut self,first:u64,count:u64,total:u64)->Result<Value>{
  ensure!(!self.quota_pending()?,"Backpressure: relocation pending");ensure!(count<=4096,"delete batch cap");self.quota_checkpoint()?;
  let rows:Vec<Change>=(first..first.checked_add(count).context("range overflow")?).map(|i|(0,key(i),None)).collect();
  self.backend.apply(&rows)?;self.quota_inventory(total)
 }
 pub fn quota_relocate(&mut self,total:u64,steps:u64)->Result<Value>{
  ensure!(steps>0,"steps must be positive");let mut snapshots=Vec::new();
  if !self.quota_pending()?{
   let mut cursor=Vec::new();let mut live=0u64;
   loop{let rows=self.backend.range(0,&cursor,128)?;if rows.is_empty(){break;}
    for(_,loc)in &rows{ensure!(loc.len()==48,"corrupt locator");live=live.checked_add(u32::from_le_bytes(loc[12..16].try_into()?)as u64).context("live overflow")?;}
    cursor=rows.last().unwrap().0.clone();cursor.push(0);
   }
   self.quota_admit(total,live,true)?;self.quota_checkpoint()?;
   let mut generation=self.generation.checked_add(1).context("generation overflow")?;
   while self.dir.join(format!("pack-{generation:08}.dat")).exists(){generation=generation.checked_add(1).context("generation overflow")?;}
   let file=OpenOptions::new().create_new(true).append(true).read(true).open(self.dir.join(format!("pack-{generation:08}.dat")))?;file.sync_all()?;
   self.backend.apply(&[(3,b"active-pack".to_vec(),Some(generation.to_le_bytes().to_vec())),(3,MOVING.to_vec(),Some(generation.to_le_bytes().to_vec())),(3,END.to_vec(),Some(0u64.to_le_bytes().to_vec()))])?;
   self.pack=file;self.generation=generation;self.pack_bytes=0;fault("quota_after_relocation_start");
  }
  let(mut cursor,mut moved,mut batches)=(Vec::new(),0u64,0u64);let window=self.budget/16;
  loop{let entries=self.backend.range(0,&cursor,128)?;if entries.is_empty(){break;}
   let mut rows=Vec::new();let mut bytes=0;
   for(k,loc)in &entries{
    ensure!(loc.len()==48,"corrupt locator");if u32::from_le_bytes(loc[..4].try_into()?)==self.generation{continue;}
    let size=u32::from_le_bytes(loc[12..16].try_into()?)as u64;ensure!(size<=1<<20&&size<=window,"record exceeds relocation window");
    if bytes+size>window{snapshots.push(self.quota_publish(&rows,total,true)?);moved+=rows.len()as u64;batches+=1;fault("quota_during_relocation");
     if batches>=steps{return Ok(json!({"complete":false,"moved":moved,"batches":batches,"snapshots":snapshots}));}rows.clear();bytes=0;
    }
    // Admission precedes payload allocation, and counts all obsolete packs.
    self.quota_admit(total,bytes+size,true)?;rows.push((k.clone(),self.read_location(loc)?));bytes+=size;
   }
   if !rows.is_empty(){snapshots.push(self.quota_publish(&rows,total,true)?);moved+=rows.len()as u64;batches+=1;fault("quota_during_relocation");
    if batches>=steps{return Ok(json!({"complete":false,"moved":moved,"batches":batches,"snapshots":snapshots}));}}
   cursor=entries.last().unwrap().0.clone();cursor.push(0);
  }
  self.quota_checkpoint()?;self.backend.apply(&[(3,MOVING.to_vec(),None)])?;snapshots.push(self.quota_inventory(total)?);
  Ok(json!({"complete":true,"moved":moved,"batches":batches,"snapshots":snapshots}))
 }
}
