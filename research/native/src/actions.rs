//! Finite trusted action fixture protocol; not a general Bazel evaluator.
#![allow(dead_code)]
use anyhow::{Context,Result,ensure,bail};
use rusqlite::{Connection,OptionalExtension,params};
use serde::{Deserialize,Serialize};
use serde_json::{Value,json};
use sha2::{Digest,Sha256};
use std::collections::{BTreeMap,BTreeSet};
use std::fs::{self,File,OpenOptions};
use std::io::{Read,Write};
use std::path::{Component,Path,PathBuf};
use std::process::{Child,Command,Stdio};
use std::time::{Duration,Instant};
use crate::lifetime;
#[path="source_tree.rs"] pub mod source_tree;

pub fn hex(bytes:&[u8])->String {bytes.iter().map(|b|format!("{b:02x}")).collect()}
pub fn hash(bytes:&[u8])->String {hex(&Sha256::digest(bytes))}
pub fn digest(path:&Path)->Result<(String,u64)> {
    ensure!(fs::symlink_metadata(path)?.file_type().is_file(),"input/output must be a regular file");
    let mut file=File::open(path)?;let mut h=Sha256::new();let mut size=0;let mut buffer=[0_u8;65536];
    loop {let n=file.read(&mut buffer)?;if n==0 {break;}h.update(&buffer[..n]);size+=n as u64;}
    Ok((hex(&h.finalize()),size))
}
pub fn emit(event:&str,value:Value)->Result<()> {let mut value=value;value["event"]=json!(event);println!("{value}");std::io::stdout().flush()?;Ok(())}
fn valid_id(id:&str)->bool {!id.is_empty() && id.len()<=64 && id.bytes().all(|b|b.is_ascii_alphanumeric() || b==b'_' || b==b'-')}
fn safe_path(value:&str)->bool {!value.is_empty() && !value.contains('\\') && Path::new(value).components().all(|c|matches!(c,Component::Normal(_)))}
#[derive(Clone,Serialize,Deserialize)] #[serde(deny_unknown_fields)]
pub struct Node {pub id:String,pub sources:Vec<String>,pub deps:Vec<String>,pub flavor:String}
#[derive(Clone,Serialize,Deserialize)] #[serde(deny_unknown_fields)]
pub struct Plan {pub nodes:Vec<Node>,pub roots:Vec<String>}
#[derive(Serialize,Deserialize)] #[serde(deny_unknown_fields)]
pub struct Sealed {pub protocol:String,pub tool:String,pub sources:BTreeMap<String,String>,pub plan:Plan,#[serde(default,skip_serializing_if="Option::is_none")] pub source_tree:Option<String>}
impl Plan {
    pub fn validate(&self)->Result<BTreeSet<String>> {
        ensure!(!self.nodes.is_empty() && self.nodes.len()<=256 && !self.roots.is_empty() && self.roots.len()<=256,"finite graph size invalid");
        let mut nodes=BTreeMap::new();
        for node in &self.nodes {
            ensure!(valid_id(&node.id) && nodes.insert(node.id.clone(),node).is_none(),"invalid/duplicate node id");
            ensure!(node.flavor.len()<=4096 && node.sources.len()<=256 && node.deps.len()<=256,"node payload too large");
            ensure!(node.sources.iter().all(|p|safe_path(p)),"unsafe source path");
        }
        fn visit(id:&str,nodes:&BTreeMap<String,&Node>,visiting:&mut BTreeSet<String>,done:&mut BTreeSet<String>)->Result<()> {
            if done.contains(id) {return Ok(());}
            ensure!(visiting.insert(id.into()),"dependency cycle");
            for dep in &nodes.get(id).context("unknown dependency/root")?.deps {visit(dep,nodes,visiting,done)?;}
            visiting.remove(id);done.insert(id.into());Ok(())
        }
        let mut all=BTreeSet::new();for id in nodes.keys() {visit(id,&nodes,&mut BTreeSet::new(),&mut all)?;}
        let mut needed=BTreeSet::new();for id in &self.roots {visit(id,&nodes,&mut BTreeSet::new(),&mut needed)?;}
        Ok(needed)
    }
}
pub struct Store {pub root:PathBuf,pub db:Connection,serial:u64,generation:u64}
impl Store {
    pub fn open(root:&Path,generation:u64)->Result<Self> {
        for dir in ["blobs","incoming","control/attempts"] {fs::create_dir_all(root.join(dir))?;ensure!(!fs::symlink_metadata(root.join(dir))?.file_type().is_symlink(),"symlink store directory");}
        let db=Connection::open(root.join("control/actions.db"))?;db.busy_timeout(Duration::from_secs(10))?;
        db.execute_batch("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;PRAGMA mmap_size=0;PRAGMA cache_size=-2048;
            CREATE TABLE IF NOT EXISTS plans(context TEXT PRIMARY KEY,data BLOB NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS results(key TEXT PRIMARY KEY,definition BLOB NOT NULL,digest TEXT NOT NULL,record_hash TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,generation INTEGER NOT NULL,node TEXT NOT NULL,key TEXT NOT NULL,state TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS source_snapshots(root TEXT PRIMARY KEY,record_hash TEXT NOT NULL) WITHOUT ROWID;
            UPDATE attempts SET state='abandoned' WHERE state='running';")?;
        Ok(Self{root:root.into(),db,serial:0,generation})
    }
    pub fn cas(&self,id:&str)->Result<PathBuf> {
        ensure!(id.len()==64 && id.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)),"invalid digest");
        let path=self.root.join("blobs").join(format!("{id}.blob"));ensure!(digest(&path)?.0==id,"CAS integrity mismatch");Ok(path)
    }
    pub fn ingest(&mut self,source:&Path)->Result<String> {
        Ok(self.ingest_status(source)?.0)
    }
    pub fn ingest_status(&mut self,source:&Path)->Result<(String,bool)> {
        ensure!(fs::symlink_metadata(source)?.file_type().is_file(),"ingest requires regular file");
        self.serial+=1;let temp=self.root.join("incoming").join(format!("{}-{}",self.generation,self.serial));
        let mut input=File::open(source)?;let mut output=OpenOptions::new().write(true).create_new(true).open(&temp)?;
        let mut h=Sha256::new();let mut buffer=[0_u8;65536];
        loop {let n=input.read(&mut buffer)?;if n==0 {break;}output.write_all(&buffer[..n])?;h.update(&buffer[..n]);}
        output.sync_all()?;drop(output);let id=hex(&h.finalize());let target=self.root.join("blobs").join(format!("{id}.blob"));
        let fresh=!target.exists();if !fresh {self.cas(&id)?;fs::remove_file(temp)?;}else{fs::rename(temp,target)?;}
        Ok((id,fresh))
    }
    pub fn seal(&mut self,plan_path:&Path,workspace:&Path,tool:&Path)->Result<(String,Sealed)> {
        let mut bytes=Vec::new();File::open(plan_path)?.take(1_048_577).read_to_end(&mut bytes)?;ensure!(bytes.len()<=1_048_576,"manifest exceeds 1MiB");
        let plan:Plan=serde_json::from_slice(&bytes)?;plan.validate()?;let workspace=workspace.canonicalize()?;
        let mut sources=BTreeMap::new();
        for node in &plan.nodes {for name in &node.sources {
            if sources.contains_key(name) {continue;}
            let source=workspace.join(name);ensure!(source.canonicalize()?.starts_with(&workspace),"source escapes workspace");
            sources.insert(name.clone(),self.ingest(&source)?);
        }}
        let sealed=Sealed{protocol:"pbe-action-plan/v1".into(),tool:self.ingest(tool)?,sources,plan,source_tree:None};let bytes=serde_json::to_vec(&sealed)?;let context=hash(&bytes);
        self.db.execute("INSERT OR IGNORE INTO plans VALUES (?,?)",params![context,bytes])?;
        ensure!(self.load(&context)?.tool==sealed.tool,"sealed context collision");Ok((context,sealed))
    }
    pub fn seal_tree(&mut self,root:&str,plan_path:&str,tool_path:&str)->Result<(String,Sealed)> {
        let view=source_tree::View::open(self,root)?;
        let plan_bytes=view.read(plan_path)?;let plan:Plan=serde_json::from_slice(&plan_bytes)?;plan.validate()?;
        let tool=view.file(tool_path)?.digest;self.cas(&tool)?;let mut sources=BTreeMap::new();
        for node in &plan.nodes {for name in &node.sources {sources.insert(name.clone(),view.file(name)?.digest);}}
        let sealed=Sealed{protocol:"pbe-action-plan/v2".into(),tool,sources,plan,source_tree:Some(root.into())};
        let bytes=serde_json::to_vec(&sealed)?;let context=hash(&bytes);self.db.execute("INSERT OR IGNORE INTO plans VALUES (?,?)",params![context,bytes])?;
        self.load(&context)?;Ok((context,sealed))
    }
    pub fn load(&self,context:&str)->Result<Sealed> {
        let bytes:Vec<u8>=self.db.query_row("SELECT data FROM plans WHERE context=?",[context],|r|r.get(0))?;
        ensure!(hash(&bytes)==context,"sealed plan integrity mismatch");let sealed:Sealed=serde_json::from_slice(&bytes)?;
        match (&*sealed.protocol,&sealed.source_tree) {
            ("pbe-action-plan/v1",None)=>{},
            ("pbe-action-plan/v2",Some(root))=>{let view=source_tree::View::open(self,root)?;for (name,id) in &sealed.sources {ensure!(view.file(name)?.digest==*id,"source tree binding mismatch");}},
            _=>bail!("unknown/inconsistent sealed protocol"),
        }
        sealed.plan.validate()?;Ok(sealed)
    }
    fn result(&self,key:&str,definition:&[u8])->Result<Option<String>> {
        let row:Option<(Vec<u8>,String,String)>=self.db.query_row("SELECT definition,digest,record_hash FROM results WHERE key=?",[key],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional()?;
        if let Some((saved,id,record))=row {
            ensure!(saved==definition && hash(&saved)==key && record==hash(&serde_json::to_vec(&(key,&id))?),"action result integrity mismatch");self.cas(&id)?;Ok(Some(id))
        }else{Ok(None)}
    }
    fn commit(&mut self,key:&str,definition:&[u8],id:&str,attempt:&str)->Result<()> {
        if let Some(old)=self.result(key,definition)? {ensure!(old==id,"non-deterministic action result");}
        let record=hash(&serde_json::to_vec(&(key,id))?);let tx=self.db.transaction()?;
        tx.execute("INSERT OR IGNORE INTO results VALUES (?,?,?,?)",params![key,definition,id,record])?;
        tx.execute("UPDATE attempts SET state='complete' WHERE id=?",[attempt])?;tx.commit()?;Ok(())
    }
}
#[derive(Clone,Serialize)]
pub struct Completed {pub key:String,pub digest:String,pub cache_hit:bool}
struct Active {node:String,key:String,definition:Vec<u8>,attempt:String,dir:PathBuf,child:Child,start:Instant,reaped:bool}
impl Drop for Active {fn drop(&mut self){if !self.reaped {let _=self.child.kill();let _=self.child.wait();}}}

/// A leaf publishes its output directly into CAS. The temporary file is inside
/// CAS, never a build output tree. Concurrent identical publications are safe.
pub fn publish_bytes(root:&Path,bytes:&[u8])->Result<String> {
    let id=hash(bytes);let target=root.join("blobs").join(format!("{id}.blob"));
    if target.exists() {ensure!(digest(&target)?.0==id,"CAS integrity mismatch");return Ok(id);}
    let nonce=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)?.as_nanos();
    let temp=root.join("incoming").join(format!("leaf-{}-{nonce}",std::process::id()));
    let mut file=OpenOptions::new().write(true).create_new(true).open(&temp)?;file.write_all(bytes)?;file.sync_all()?;drop(file);
    // hard_link is atomic create-if-absent on both qualified filesystems. It also
    // avoids Unix rename replacing an existing object under a concurrent writer.
    match fs::hard_link(&temp,&target) {
        Ok(())=>{},Err(error) if error.kind()==std::io::ErrorKind::AlreadyExists=>{ensure!(digest(&target)?.0==id,"CAS collision/corruption");},Err(error)=>return Err(error.into()),
    }
    fs::remove_file(temp)?;Ok(id)
}

pub fn execute(store:&mut Store,sealed:&Sealed,context:&str,generation:&lifetime::Recovery,containment:&lifetime::Containment,jobs:usize,timeout:Duration)->Result<Value> {
    ensure!((1..=8).contains(&jobs) && !timeout.is_zero(),"invalid jobs/timeout");
    let needed=sealed.plan.validate()?;let tool=store.cas(&sealed.tool)?;
    #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;fs::set_permissions(&tool,fs::Permissions::from_mode(0o755))?;}
    let start=Instant::now();let mut done=BTreeMap::<String,Completed>::new();let mut active=Vec::<Active>::new();
    let mut executed=0;let mut hits=0;let mut max_active=0;
    emit("plan_sealed",json!({"context":context,"generation":generation.id,"needed":needed.len(),"containment":containment.name()}))?;
    while done.len()<needed.len() {
        let mut progressed=false;
        // Reap before publishing a result or making dependants runnable.
        let mut i=0;
        while i<active.len() {
            if let Some(status)=active[i].child.try_wait()? {
                let mut task=active.remove(i);task.reaped=true;progressed=true;
                emit("reaped",json!({"node":task.node,"attempt":task.attempt,"success":status.success()}))?;
                if !status.success() {store.db.execute("UPDATE attempts SET state='failed' WHERE id=?",[&task.attempt])?;bail!("action {} failed: {status}",task.node);}
                let stdout=task.dir.join("stdout.jsonl");ensure!(fs::metadata(&stdout)?.len()<=16384,"tool receipt too large");
                let receipt:Value=serde_json::from_slice(&fs::read(stdout)?)?;
                ensure!(receipt["event"]=="tool_finished" && receipt["generation"]==generation.id,"invalid tool receipt");
                let id=receipt["output_digest"].as_str().context("missing output digest")?;
                let artifact=store.cas(id)?;let bytes=fs::read(&artifact)?;
                ensure!(bytes.len()==65 && bytes[64]==b'\n' && bytes[..64].iter().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(b)),"invalid fixture output");
                lifetime::pause("actions-before-commit")?;
                store.commit(&task.key,&task.definition,id,&task.attempt)?;
                lifetime::pause("actions-after-commit")?;
                emit("committed",json!({"node":task.node,"key":task.key,"digest":id,"attempt":task.attempt}))?;
                done.insert(task.node.clone(),Completed{key:task.key.clone(),digest:id.into(),cache_hit:false});
            }else{
                if active[i].start.elapsed()>timeout {store.db.execute("UPDATE attempts SET state='failed' WHERE id=?",[&active[i].attempt])?;bail!("action {} timed out",active[i].node);}
                i+=1;
            }
        }
        for node in &sealed.plan.nodes {
            if active.len()>=jobs {break;}
            if !needed.contains(&node.id) || done.contains_key(&node.id) || active.iter().any(|a|a.node==node.id) || !node.deps.iter().all(|d|done.contains_key(d)) {continue;}
            let mut digests=Vec::new();
            for name in &node.sources {digests.push(sealed.sources.get(name).context("unsealed source")?.clone());}
            for name in &node.deps {digests.push(done[name].digest.clone());}
            let inputs:Vec<_>=digests.iter().enumerate().map(|(i,d)|(format!("{i}.in"),d)).collect();
            let definition=serde_json::to_vec(&json!({"protocol":"pbe-action/v1","tool":sealed.tool,"environment":{"PBE_ACTION_FLAVOR":node.flavor},"inputs":inputs}))?;
            let key=hash(&definition);
            // Validate every input closure, even on an AC hit. GC must not leave
            // a successful reference to a missing/corrupt object.
            let paths:Vec<_>=digests.iter().map(|id|store.cas(id)).collect::<Result<_>>()?;
            if let Some(id)=store.result(&key,&definition)? {
                emit("cached",json!({"node":node.id,"key":key,"digest":id}))?;
                done.insert(node.id.clone(),Completed{key,digest:id,cache_hit:true});hits+=1;progressed=true;continue;
            }
            if active.iter().any(|a|a.key==key) {continue;}
            store.serial+=1;let attempt=format!("{}-{}",generation.id,store.serial);let dir=store.root.join("control/attempts").join(&attempt);fs::create_dir(&dir)?;
            store.db.execute("INSERT INTO attempts VALUES (?,?,?,?,'running')",params![attempt,i64::try_from(generation.id)?,node.id,key])?;
            emit("started",json!({"node":node.id,"key":key,"attempt":attempt,"deps":node.deps}))?;
            lifetime::pause("actions-after-running")?;
            let mut command=Command::new(&tool);command.env_clear().env("PBE_ACTION_FLAVOR",&node.flavor)
                .arg("--cas-root").arg(&store.root).arg("--generation-file").arg(&generation.path).arg("--generation-id").arg(generation.id.to_string())
                .stdin(Stdio::null()).stdout(File::create(dir.join("stdout.jsonl"))?).stderr(File::create(dir.join("stderr.txt"))?);
            for path in paths {command.arg("--input").arg(path);}
            #[cfg(feature="lifecycle-probe")] for key in ["PBE_LIFETIME_PAUSE","PBE_LIFETIME_MARKERS"] {if let Some(value)=std::env::var_os(key) {command.env(key,value);}}
            containment.prepare(&mut command);
            let child=match command.spawn() {Ok(child)=>child,Err(error)=>{store.db.execute("UPDATE attempts SET state='failed' WHERE id=?",[&attempt])?;return Err(error.into());}};
            let pid=child.id();active.push(Active{node:node.id.clone(),key:key.clone(),definition,attempt:attempt.clone(),dir,child,start:Instant::now(),reaped:false});
            emit("spawned",json!({"node":node.id,"key":key,"attempt":attempt,"pid":pid}))?;
            executed+=1;max_active=max_active.max(active.len());progressed=true;
        }
        ensure!(progressed || !active.is_empty(),"scheduler stalled");
        if !progressed {std::thread::sleep(Duration::from_millis(1));}
    }
    ensure!(active.is_empty(),"unreaped work at completion");
    let roots:BTreeMap<_,_>=sealed.plan.roots.iter().map(|id|(id.clone(),done[id].digest.clone())).collect();
    Ok(json!({"context":context,"generation":generation.id,"nodes":done,"roots":roots,"executed":executed,"cache_hits":hits,"max_active":max_active,"elapsed_seconds":start.elapsed().as_secs_f64(),"materialized_output_bytes":0,"artifact_store":"cas","local_ac":"enabled"}))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn node(id:&str,deps:Vec<&str>)->Node {Node{id:id.into(),deps:deps.into_iter().map(String::from).collect(),sources:vec!["inputs/a".into()],flavor:"v".into()}}
    #[test] fn graph_validation_and_demand() {
        let mut p=Plan{nodes:vec![node("a",vec![]),node("b",vec!["a"]),node("unused",vec![])],roots:vec!["b".into()]};assert_eq!(p.validate().unwrap().len(),2);
        p.nodes[0].deps.push("b".into());assert!(p.validate().is_err());p.nodes[0].deps=vec!["missing".into()];assert!(p.validate().is_err());
    }
    #[test] fn reject_unsafe_names_and_unknown_fields() {
        for p in ["../x","/x","a/../x","C:\\x"] {assert!(!safe_path(p));}
        assert!(!valid_id("../x"));assert!(serde_json::from_str::<Plan>(r#"{"nodes":[],"roots":[],"extra":1}"#).is_err());
    }
}
