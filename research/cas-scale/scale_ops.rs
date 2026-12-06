// Included in composition. Fixture utilities retain canonical CAS bytes/identity.
use std::{cmp::Reverse,collections::BinaryHeap,io::{BufReader,BufWriter,Read,Seek,SeekFrom}};
use sha2::{Digest,Sha256};
const FRONTIER:&[u8]=b"scale-frontier";
const CORPUS:&[u8]=b"scale-corpus";

fn leaf_key(id:u64)->[u8;32]{let mut h=Sha256::new();h.update(b"PBE/native-slice/record/v1\0");h.update(9u64.to_le_bytes());h.update(b"unrelated");h.update(8u64.to_le_bytes());h.update(id.to_le_bytes());h.update(0u64.to_le_bytes());h.finalize().into()}
fn make_corpus(c:&Value)->Result<Value>{
 let _scratch=crate::budget::ledger().take(crate::budget::STORE,64<<20,64<<20)?;let dir=Path::new(c["path"].as_str().context("corpus path")?);fs::create_dir(dir)?;
 let count=n(c,"count",100000000);ensure!((1..=100000000).contains(&count),"corpus size");let began=Instant::now();let mut runs=Vec::new();
 for first in (0..count).step_by(1000000){
  let end=(first+1000000).min(count);let mut rows=Vec::<[u8;40]>::new();rows.try_reserve_exact((end-first)as usize).context("ResourceExhausted: sort run")?;
  for id in first..end{let mut row=[0u8;40];row[..32].copy_from_slice(&leaf_key(id));row[32..].copy_from_slice(&id.to_le_bytes());rows.push(row);}
  ensure!(rows[0][..32]==record("unrelated",first.to_le_bytes().to_vec(),vec![]).id(),"fixture canonical identity");rows.sort_unstable();
  let name=format!("run-{:03}.bin",runs.len());let mut output=BufWriter::with_capacity(1<<20,OpenOptions::new().create_new(true).write(true).open(dir.join(&name))?);let mut hash=Sha256::new();
  for row in &rows{output.write_all(row)?;hash.update(row);}output.flush()?;output.get_ref().sync_all()?;runs.push(json!({"file":name,"first":first,"count":end-first,"sha256":hex(&hash.finalize())}));
 }
 let mut inputs=Vec::new();let mut remaining=Vec::new();let mut heap=BinaryHeap::new();
 for (i,run)in runs.iter().enumerate(){let mut f=BufReader::with_capacity(65536,File::open(dir.join(run["file"].as_str().unwrap()))?);let mut row=[0u8;40];f.read_exact(&mut row)?;heap.push(Reverse((row,i)));inputs.push(f);remaining.push(run["count"].as_u64().unwrap()-1);}
 let mut output=BufWriter::with_capacity(1<<20,OpenOptions::new().create_new(true).write(true).open(dir.join("sorted.bin"))?);let mut hash=Sha256::new();let mut previous=None;let mut written=0;
 while let Some(Reverse((row,i)))=heap.pop(){if let Some(prev)=previous{ensure!(prev<row,"duplicate/unsorted corpus");}previous=Some(row);output.write_all(&row)?;hash.update(row);written+=1;
  if remaining[i]>0{let mut next=[0u8;40];inputs[i].read_exact(&mut next)?;heap.push(Reverse((next,i)));remaining[i]-=1;}
 }
 ensure!(written==count,"corpus count");output.flush()?;output.get_ref().sync_all()?;
 let receipt=json!({"count":count,"bytes":count*40,"record_bytes":40,"sha256":hex(&hash.finalize()),"runs":runs,"wall_ns":began.elapsed().as_nanos()as u64});let mut manifest=OpenOptions::new().create_new(true).write(true).open(dir.join("corpus.json"))?;manifest.write_all(serde_json::to_string_pretty(&receipt)?.as_bytes())?;manifest.sync_all()?;Ok(receipt)
}
fn scale_seed(s:&mut Store,q:u64,c:&Value)->Result<Value>{
 let _scratch=crate::budget::ledger().take(crate::budget::STORE,4<<20,4<<20)?;
 let dir=Path::new(c["corpus"].as_str().context("corpus path")?);let manifest:Value=serde_json::from_slice(&crate::budget::read_bounded(&dir.join("corpus.json"),65536)?)?;let digest=unhex(manifest["sha256"].as_str().context("corpus hash")?)?;
 let max=manifest["count"].as_u64().context("corpus count")?;ensure!(max<=100000000&&File::open(dir.join("sorted.bin"))?.metadata()?.len()==max*40,"corpus length");
 if let Some(old)=s.backend.get(3,CORPUS)?{ensure!(old==digest,"corpus identity changed");}
 let frontier=s.backend.get(3,FRONTIER)?;let mut count=0;let mut previous=Vec::new();
 if let Some(v)=frontier{ensure!(v.len()==40,"invalid fixture frontier");count=u64::from_le_bytes(v[..8].try_into()?);previous=v[8..].to_vec();}
 let target=n(c,"count",max);ensure!(target>=count&&target<=max,"invalid fixture target");let initial=count;
 let mut input=BufReader::with_capacity(1<<20,File::open(dir.join("sorted.bin"))?);input.seek(SeekFrom::Start(count*40))?;let began=Instant::now();let mut batches=0;
 while count<target{
  let mut rows=Vec::new();let end=(count+4096).min(target);
  while count<end{let mut raw=[0u8;40];input.read_exact(&mut raw)?;let id=u64::from_le_bytes(raw[32..].try_into()?);ensure!(id<max&&raw[..32]>previous[..],"invalid sorted fixture row");let record=record("unrelated",id.to_le_bytes().to_vec(),vec![]);let key=record.id();ensure!(key==raw[..32],"fixture identity mismatch");previous=key.clone();rows.push((key,record.encode()?));count+=1;}
  let mut cursor=count.to_le_bytes().to_vec();cursor.extend(&previous);s.cas_publish(&rows,&[(3,FRONTIER.to_vec(),Some(cursor)),(3,CORPUS.to_vec(),Some(digest.clone()))],q)?;batches+=1;storage::fault("scale_after_fixture_batch");
  if batches>=n(c,"batches",u64::MAX){break;}
 }
 Ok(json!({"before":initial,"seeded":count-initial,"inventory":count,"batches":batches,"seed_ns":began.elapsed().as_nanos()as u64,"corpus_sha256":hex(&digest)}))
}
fn scale_read(s:&mut Store,c:&Value)->Result<Value>{
 let _scratch=crate::budget::ledger().take(crate::budget::STORE,8<<20,8<<20)?;
 let path=Path::new(c["queries"].as_str().context("queries")?);let bytes=crate::budget::read_bounded(path,4000000)?;ensure!(!bytes.is_empty()&&bytes.len()%40==0,"query length");let began=Instant::now();let mut sum=0u64;let mut hash=Sha256::new();
 for row in bytes.chunks_exact(40){let key=&row[..32];let id=u64::from_le_bytes(row[32..].try_into()?);let value=load(s,key,"unrelated")?;ensure!(value.refs.is_empty()&&value.data==id.to_le_bytes(),"full-read payload oracle");hash.update(key);hash.update(&value.data);sum=sum.wrapping_add(id);}
 Ok(json!({"reads":bytes.len()/40,"read_ns":began.elapsed().as_nanos()as u64,"id_sum":sum,"trace_sha256":hex(&hash.finalize()),"pack_read_bytes":s.pack_read_bytes}))
}
fn scale_count(s:&Store)->Result<Value>{let Backend::Sql(db)=&s.backend else{unreachable!()};let mut counts=BTreeMap::new();for table in ["cas_records","cas_edges","cas_bindings","cas_live"]{counts.insert(table,db.query_row(&format!("SELECT count(*) FROM {table}"),[],|r|r.get::<_,i64>(0))?);}let integrity:String=db.query_row("PRAGMA quick_check",[],|r|r.get(0))?;ensure!(integrity=="ok","catalog quick_check");Ok(json!({"counts":counts,"integrity":integrity}))}
fn scale_closure(s:&mut Store,q:u64,c:&Value)->Result<Value>{
 let count=n(c,"count",1000000);ensure!(count>0&&count<=1000000,"closure bound");let mut last=Vec::new();let mut rows=Vec::new();let mut changes=Vec::new();
 for i in 0..count{let r=record("scale-link",i.to_le_bytes().to_vec(),if i==0{vec![]}else{vec![last.clone()]});let key=r.id();if i>0{let mut edge=key.clone();edge.extend(0u64.to_be_bytes());changes.push((1,edge,Some(last)));}last=key.clone();rows.push((key,r.encode()?));
  if rows.len()==1024||i+1==count{if i+1==count{changes.push((3,binding(&[0x53;32],"//:closure")?,Some(bound(&last))));}s.cas_publish(&rows,&changes,q)?;rows.clear();changes.clear();}
 }
 Ok(json!({"count":count,"root":hex(&last),"context":hex(&[0x53;32]),"label":"//:closure"}))
}
