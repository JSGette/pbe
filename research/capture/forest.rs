use super::*;
use serde::{Serialize,Deserialize};
use std::collections::BTreeSet;
include!("source_validation.rs");
#[derive(Clone,Serialize,Deserialize)]#[serde(deny_unknown_fields)]
struct Entry{name:String,kind:String,id:String,executable:bool}
#[derive(Default,Serialize)]pub struct Counts{entries:usize,files:usize,bytes:u64}
#[derive(Default,Serialize)]struct BatchStats{offered_records:usize,publish_calls:usize,publish_ns:u64,peak_records:usize,peak_encoded_bytes:usize}
struct Batch{records:Vec<Record>,ids:BTreeSet<Vec<u8>>,bytes:usize,limit:usize,stats:BatchStats}
fn size(r:&Record)->usize{17+r.kind.len()+r.data.len()+32*r.refs.len()}
impl Batch{
 fn new(limit:usize)->Result<Self>{ensure!((1..=256).contains(&limit),"batch record limit");Ok(Self{records:vec![],ids:BTreeSet::new(),bytes:0,limit,stats:BatchStats::default()})}
 fn flush(&mut self,s:&mut Store,q:u64)->Result<()>{
  if self.records.is_empty(){return Ok(());}
  let t=Instant::now();put(s,&self.records,&[],q)?;self.stats.publish_ns+=t.elapsed().as_nanos()as u64;self.stats.publish_calls+=1;
  self.records.clear();self.ids.clear();self.bytes=0;storage::fault("source_after_batch");Ok(())
 }
 fn offer(&mut self,s:&mut Store,r:&Record,q:u64)->Result<()>{
  self.stats.offered_records+=1;let id=r.id();if self.ids.contains(&id){return Ok(());}
  let bytes=size(r);ensure!(bytes<=256<<10,"source batch byte bound");
  if self.records.len()==self.limit||self.bytes+bytes>256<<10{self.flush(s,q)?;}
  self.ids.insert(id);self.bytes+=bytes;self.records.push(r.clone());
  self.stats.peak_records=self.stats.peak_records.max(self.records.len());self.stats.peak_encoded_bytes=self.stats.peak_encoded_bytes.max(self.bytes);Ok(())
 }
}
fn pause(v:Value)->Result<()>{emit(&v)?;let mut line=String::new();io::stdin().read_line(&mut line)?;ensure!(line.trim()=="continue","source probe cancelled");Ok(())}
fn scan(s:&mut Store,path:&Path,root:&Path,depth:usize,capture:bool,q:u64,counts:&mut Counts,batch:&mut Batch,trace:bool)->Result<Record>{
 ensure!(depth<=64,"source depth limit");let meta=fs::symlink_metadata(path)?;ensure!(meta.is_dir()&&!metadata_link(&meta),"symlink/reparse/non-directory rejected");
 let mut children=Vec::new();for item in fs::read_dir(path)?{ensure!(children.len()<64,"directory child limit");children.push(item?);}children.sort_by_key(|e|e.file_name());
 let mut entries=Vec::new();let mut refs=Vec::new();let mut folded=BTreeSet::new();
 for child in children{
  counts.entries+=1;ensure!(counts.entries<=4096&&depth<64,"source entry/depth limit");let name=child.file_name().into_string().map_err(|_|anyhow::anyhow!("source name encoding"))?;
  ensure!(name_valid(&name)&&folded.insert(name.to_ascii_lowercase()),"unsupported name or case collision");let path=child.path();let meta=fs::symlink_metadata(&path)?;ensure!(!metadata_link(&meta),"symlink/reparse rejected");
  let r=if meta.is_dir(){scan(s,&path,root,depth+1,capture,q,counts,batch,trace)?}else{
   ensure!(meta.is_file()&&meta.len()<=65536,"source type/size limit");
   if trace{pause(json!({"ready":true,"point":"before_file","pass":if capture{1}else{2},"name":path.strip_prefix(root)?.to_string_lossy().replace('\\',"/")}))?;}
   let mut bytes=Vec::new();use std::io::Read;File::open(&path)?.take(65537).read_to_end(&mut bytes)?;ensure!(bytes.len()<=65536,"source grew past limit");counts.files+=1;counts.bytes+=bytes.len()as u64;let r=record("blob",bytes,vec![]);if capture{batch.offer(s,&r,q)?;}r
  };
  let kind=if meta.is_dir(){"directory"}else{"file"};entries.push(Entry{name,kind:kind.into(),id:hex(&r.id()),executable:meta.is_file()&&executable(&meta)});refs.push(r.id());
 }
 let dir=record("directory",canonical(&entries)?,refs);if capture{batch.offer(s,&dir,q)?;}Ok(dir)
}
const V1:&[u8]=b"portable-ascii-cas/v1;two-scans";
const V2:&[u8]=b"portable-ascii-cas/v2";
pub fn capture(s:&mut Store,path:&Path,q:u64,c:&Value)->Result<Value>{
 ensure!(!metadata_link(&fs::symlink_metadata(path)?),"workspace reparse root");let workspace=path.canonicalize()?;let cas=s.dir.canonicalize()?;ensure!(!workspace.starts_with(&cas)&&!cas.starts_with(&workspace),"CAS/workspace must be disjoint");
 let mut batch=Batch::new(n(c,"batch_records",64)as usize)?;let trace=c["trace_scan"]==true;
 let mut first=Counts::default();let t=Instant::now();let tree=scan(s,&workspace,&workspace,0,true,q,&mut first,&mut batch,trace)?;batch.flush(s,q)?;let first_ns=t.elapsed().as_nanos()as u64;
 if c["pause"].as_str()==Some("after_capture"){pause(json!({"ready":true,"point":"after_capture","tree":hex(&tree.id())}))?;}
 let mut second=Counts::default();let t=Instant::now();let check=scan(s,&workspace,&workspace,0,false,q,&mut second,&mut batch,trace)?;let verify_ns=t.elapsed().as_nanos()as u64;ensure!(tree.id()==check.id(),"workspace changed between scans");
 let protocol=match c["snapshot_format"].as_str().unwrap_or("v1"){"v1"=>V1,"v2"=>V2,_=>bail!("unknown snapshot format")};
 let snapshot=record("snapshot",protocol.to_vec(),vec![tree.id()]);storage::fault("source_before_snapshot");let t=Instant::now();put(s,&[snapshot.clone()],&[(binding(&snapshot.id(),"//:snapshot")?,bound(&snapshot.id()))],q)?;let snapshot_ns=t.elapsed().as_nanos()as u64;storage::fault("source_after_snapshot");
 Ok(json!({"snapshot":hex(&snapshot.id()),"tree":hex(&tree.id()),"capture":first,"verify":second,"coherence":"two-equal-scans-not-atomic","execute_bit":cfg!(unix),"batch":batch.stats,"first_scan_including_publish_ns":first_ns,"verification_ns":verify_ns,"snapshot_publish_ns":snapshot_ns}))
}
fn entries(s:&mut Store,id:&[u8])->Result<Vec<Entry>>{let r=load(s,id,"directory")?;decode_entries(&r)}
fn decode_entries(r:&Record)->Result<Vec<Entry>>{
 ensure!(r.kind=="directory","directory type");let entries:Vec<Entry>=serde_json::from_slice(&r.data)?;ensure!(entries.len()<=64&&canonical(&entries)?==r.data,"invalid directory");
 let mut previous=String::new();let mut folded=BTreeSet::new();let mut refs=Vec::new();for e in &entries{ensure!(name_valid(&e.name)&&e.name>previous&&folded.insert(e.name.to_ascii_lowercase())&&matches!(e.kind.as_str(),"file"|"directory")&&(e.kind=="file"||!e.executable),"invalid directory entry");previous=e.name.clone();refs.push(unhex(&e.id)?);}ensure!(refs==r.refs,"directory refs mismatch");Ok(entries)
}
pub fn resolve(s:&mut Store,snapshot:&[u8],path:&str)->Result<Record>{
 let root=load(s,snapshot,"snapshot")?;ensure!((root.data==V1||root.data==V2)&&root.refs.len()==1,"snapshot protocol");let parts=components(path)?;let mut id=root.refs[0].clone();let mut kind="directory";
 for part in parts{ensure!(kind=="directory","path through file");let entries=entries(s,&id)?;let e=entries.iter().find(|e|e.name==part).context("snapshot path missing")?;id=unhex(&e.id)?;kind=if e.kind=="file"{"blob"}else{"directory"};}
 load(s,&id,kind)
}
pub fn query(s:&mut Store,snapshot:&[u8],path:&str)->Result<Value>{let r=resolve(s,snapshot,path)?;Ok(json!({"id":hex(&r.id()),"kind":r.kind,"data":String::from_utf8_lossy(&r.data),"refs":r.refs.iter().map(|r|hex(r)).collect::<Vec<_>>()}))}
include!("edits.rs");
