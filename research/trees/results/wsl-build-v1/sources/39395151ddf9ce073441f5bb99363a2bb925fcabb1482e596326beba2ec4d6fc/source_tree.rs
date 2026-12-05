//! Bounded immutable source view. No fallback to a mutable workspace.
use super::{Store,hash,digest,publish_bytes,emit};
use crate::lifetime;
use anyhow::{Context,Result,ensure,bail};
use serde::{Serialize,Deserialize};
use serde_json::{Value,json};
use std::{collections::BTreeSet,fs,path::Path};
const PROFILE:&str="portable-ascii-v1";
const PROTOCOL:&str="pbe-source-tree/v1";
const MAX_BYTES:u64=1_048_576;
#[derive(Clone,Serialize,Deserialize)] #[serde(deny_unknown_fields)]
pub struct Entry {pub name:String,pub kind:String,pub digest:String,pub executable:bool}
#[derive(Serialize,Deserialize)] #[serde(deny_unknown_fields)]
struct Directory {protocol:String,entries:Vec<Entry>}
#[derive(Serialize,Deserialize)] #[serde(deny_unknown_fields)]
struct Snapshot {protocol:String,profile:String,tree:String,excludes:Vec<String>}
#[derive(Default,Serialize)]
struct Scan {entries:usize,files:usize,directories:usize,bytes:u64,new_objects:usize,reused_objects:usize}
pub fn name_valid(name:&str)->bool {
    if name.is_empty() || name.len()>128 || name=="." || name==".." || name.ends_with('.') || !name.bytes().all(|b|b.is_ascii_alphanumeric() || b"._-".contains(&b)) {return false;}
    let stem=name.split('.').next().unwrap().to_ascii_uppercase();
    !matches!(stem.as_str(),"CON"|"PRN"|"AUX"|"NUL") && !(stem.len()==4 && (stem.starts_with("COM") || stem.starts_with("LPT")) && matches!(stem.as_bytes()[3],b'1'..=b'9'))
}
fn components(path:&str)->Result<Vec<&str>> {if path.is_empty(){return Ok(vec![]);}let parts:Vec<_>=path.split('/').collect();ensure!(parts.len()<=64 && parts.iter().all(|p|name_valid(p)),"unsafe/unsupported snapshot path");Ok(parts)}
fn canonical<T:Serialize>(value:&T)->Result<Vec<u8>> {Ok(serde_json::to_vec(&serde_json::to_value(value)?)?)}
fn metadata_link(meta:&fs::Metadata)->bool {
    #[cfg(windows)] {use std::os::windows::fs::MetadataExt;meta.file_attributes()&0x400!=0}
    #[cfg(not(windows))] {meta.file_type().is_symlink()}
}
fn executable(meta:&fs::Metadata)->bool {
    #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;meta.permissions().mode()&0o111!=0}
    #[cfg(not(unix))] {let _=meta;false}
}
fn put<T:Serialize>(store:&Store,value:&T,scan:&mut Scan)->Result<String> {
    let bytes=canonical(value)?;ensure!(bytes.len() as u64<=MAX_BYTES,"directory metadata limit");let id=hash(&bytes);
    if store.root.join("blobs").join(format!("{id}.blob")).exists(){scan.reused_objects+=1;}else{scan.new_objects+=1;}
    ensure!(publish_bytes(&store.root,&bytes)?==id,"metadata publication mismatch");Ok(id)
}
fn scan_dir(store:&mut Store,path:&Path,excluded:&Path,capture:bool,depth:usize,scan:&mut Scan)->Result<String> {
    ensure!(depth<=64,"source tree depth limit");let meta=fs::symlink_metadata(path)?;ensure!(meta.is_dir() && !metadata_link(&meta),"symlink/reparse/non-directory rejected");
    let mut children=Vec::new();
    for item in fs::read_dir(path)? {let item=item?;if item.path()==excluded {continue;}ensure!(children.len()<4096,"directory entry limit");children.push(item);}
    children.sort_by_key(|item|item.file_name());let mut folded=BTreeSet::new();let mut entries=Vec::new();scan.directories+=1;
    for child in children {
        ensure!(depth<64,"source tree path depth limit");
        scan.entries+=1;ensure!(scan.entries<=10000,"source tree entry limit");let name=child.file_name().into_string().map_err(|_|anyhow::anyhow!("non-UTF8 source name"))?;
        ensure!(name_valid(&name) && folded.insert(name.to_ascii_lowercase()),"unsupported name or case collision");
        let path=child.path();let meta=fs::symlink_metadata(&path)?;ensure!(!metadata_link(&meta),"symlink/reparse entry rejected");
        let (kind,id,exec)=if meta.is_dir() {("directory",scan_dir(store,&path,excluded,capture,depth+1,scan)?,false)}else if meta.is_file(){
            scan.files+=1;scan.bytes+=meta.len();let id=if capture {let (id,fresh)=store.ingest_status(&path)?;if fresh{scan.new_objects+=1;}else{scan.reused_objects+=1;}id}else{digest(&path)?.0};("file",id,executable(&meta))
        }else{bail!("unsupported source file type")};
        entries.push(Entry{name,kind:kind.into(),digest:id,executable:exec});
    }
    let node=Directory{protocol:PROTOCOL.into(),entries};if capture{put(store,&node,scan)}else{Ok(hash(&canonical(&node)?))}
}
pub fn snapshot(store:&mut Store,workspace:&Path)->Result<Value> {
    ensure!(!metadata_link(&fs::symlink_metadata(workspace)?),"workspace symlink/reparse root rejected");
    let workspace=workspace.canonicalize()?;ensure!(!workspace.starts_with(&store.root),"workspace must not be inside CAS");
    let excludes=if let Ok(relative)=store.root.strip_prefix(&workspace) {let value=relative.to_str().context("CAS path encoding")?.replace('\\',"/");components(&value)?;vec![value]}else{vec![]};
    let excluded=store.root.clone();let mut first=Scan::default();let tree=scan_dir(store,&workspace,&excluded,true,0,&mut first)?;
    let descriptor=Snapshot{protocol:PROTOCOL.into(),profile:PROFILE.into(),tree,excludes};let root=put(store,&descriptor,&mut first)?;
    emit("source_candidate",json!({"root":root,"tree":descriptor.tree}))?;
    lifetime::pause("source-before-validation")?;
    let mut second=Scan::default();let check=scan_dir(store,&workspace,&excluded,false,0,&mut second)?;
    ensure!(check==descriptor.tree,"workspace changed between snapshot passes");
    lifetime::pause("source-before-publish")?;
    let record=hash(&canonical(&(root.as_str(),PROFILE))?);
    store.db.execute("INSERT OR IGNORE INTO source_snapshots VALUES (?,?)",rusqlite::params![root,record])?;
    View::open(store,&root)?;
    lifetime::pause("source-after-publish")?;
    Ok(json!({"root":root,"tree":descriptor.tree,"profile":PROFILE,"excludes":descriptor.excludes,"capture":first,"verification":second,"workspace_coherence":"two-equal-scans-not-atomic"}))
}
pub struct View<'a> {store:&'a Store,root:String,descriptor:Snapshot}
impl<'a> View<'a> {
    pub fn open(store:&'a Store,root:&str)->Result<Self> {
        let record:String=store.db.query_row("SELECT record_hash FROM source_snapshots WHERE root=?",[root],|r|r.get(0))?;
        ensure!(record==hash(&canonical(&(root,PROFILE))?),"snapshot registration integrity mismatch");
        let path=store.cas(root)?;ensure!(fs::metadata(&path)?.len()<=MAX_BYTES,"snapshot descriptor limit");let bytes=fs::read(path)?;let descriptor:Snapshot=serde_json::from_slice(&bytes)?;
        ensure!(descriptor.protocol==PROTOCOL && descriptor.profile==PROFILE && canonical(&descriptor)?==bytes,"snapshot descriptor protocol/canonical mismatch");
        for path in &descriptor.excludes {components(path)?;}
        let view=Self{store,root:root.into(),descriptor};view.directory(&view.descriptor.tree)?;Ok(view)
    }
    fn directory(&self,id:&str)->Result<Directory> {
        let path=self.store.cas(id)?;ensure!(fs::metadata(&path)?.len()<=MAX_BYTES,"directory metadata limit");let bytes=fs::read(path)?;let node:Directory=serde_json::from_slice(&bytes)?;
        ensure!(node.protocol==PROTOCOL && node.entries.len()<=4096 && canonical(&node)?==bytes,"directory protocol/canonical mismatch");
        let mut previous=None;let mut folded=BTreeSet::new();
        for entry in &node.entries {
            ensure!(name_valid(&entry.name) && previous.is_none_or(|p:&str|p<entry.name.as_str()) && folded.insert(entry.name.to_ascii_lowercase()),"directory name/order/collision");
            ensure!(matches!(entry.kind.as_str(),"file"|"directory") && (entry.kind=="file" || !entry.executable),"directory entry type");
            ensure!(entry.digest.len()==64 && entry.digest.bytes().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(&b)),"entry digest encoding");previous=Some(entry.name.as_str());
        }
        Ok(node)
    }
    fn lookup(&self,path:&str)->Result<(Option<Entry>,Vec<String>)> {
        let parts=components(path)?;let mut entry=Entry{name:String::new(),kind:"directory".into(),digest:self.descriptor.tree.clone(),executable:false};let mut witness=Vec::new();
        for part in parts {ensure!(entry.kind=="directory","snapshot path ancestor is not a directory");witness.push(entry.digest.clone());let dir=self.directory(&entry.digest)?;
            let Some(found)=dir.entries.into_iter().find(|e|e.name==part) else {return Ok((None,witness));};entry=found;
        }
        Ok((Some(entry),witness))
    }
    pub fn file(&self,path:&str)->Result<Entry> {let (entry,_)=self.lookup(path)?;let entry=entry.context("snapshot path missing")?;ensure!(entry.kind=="file","snapshot path is not a file");self.store.cas(&entry.digest)?;Ok(entry)}
    pub fn read(&self,path:&str)->Result<Vec<u8>> {let entry=self.file(path)?;let path=self.store.cas(&entry.digest)?;ensure!(fs::metadata(&path)?.len()<=MAX_BYTES,"snapshot read exceeds 1MiB");Ok(fs::read(path)?)}
    pub fn query(&self,op:&str,path:&str)->Result<Value> {
        if op=="glob" {return self.glob(path);}
        let (entry,witness)=self.lookup(path)?;
        match op {
            "stat"=>Ok(json!({"root":self.root,"path":path,"entry":entry,"missing":entry.is_none(),"witness":witness})),
            "read"=>{let bytes=self.read(path)?;Ok(json!({"root":self.root,"path":path,"digest":hash(&bytes),"hex":super::hex(&bytes),"size":bytes.len(),"witness":witness}))},
            "list"=>{let entry=entry.context("snapshot path missing")?;ensure!(entry.kind=="directory","list requires directory");let node=self.directory(&entry.digest)?;Ok(json!({"root":self.root,"path":path,"directory":entry.digest,"entries":node.entries,"witness":witness}))},
            _=>bail!("unknown snapshot query"),
        }
    }
    fn glob(&self,pattern:&str)->Result<Value> {
        let parts:Vec<_>=pattern.split('/').collect();ensure!(parts.len()<=64 && parts.iter().all(|p|!p.is_empty() && *p!="." && *p!=".." && p.len()<=128 && p.bytes().all(|b|b.is_ascii_alphanumeric() || b"._-*?".contains(&b))),"unsupported glob syntax");
        fn walk(view:&View,id:&str,prefix:&str,pattern:&[&str],depth:usize,seen:&mut usize,witness:&mut Vec<String>,found:&mut Vec<String>)->Result<()> {
            ensure!(depth<=64,"glob depth limit");witness.push(id.into());let node=view.directory(id)?;
            for entry in node.entries {*seen+=1;ensure!(*seen<=10000,"glob entry limit");let name=if prefix.is_empty(){entry.name}else{format!("{prefix}/{}",entry.name)};
                if entry.kind=="directory" {walk(view,&entry.digest,&name,pattern,depth+1,seen,witness,found)?;}else if glob_match(pattern,&name.split('/').collect::<Vec<_>>()) {found.push(name);}
            }Ok(())
        }
        let mut paths=Vec::new();let mut witness=Vec::new();walk(self,&self.descriptor.tree,"",&parts,0,&mut 0,&mut witness,&mut paths)?;paths.sort();
        Ok(json!({"root":self.root,"pattern":pattern,"paths":paths,"witness":witness}))
    }
}
fn component_match(pattern:&str,name:&str)->bool {
    let p=pattern.as_bytes();let n=name.as_bytes();let mut dp=vec![vec![false;n.len()+1];p.len()+1];dp[0][0]=true;
    for i in 0..p.len(){for j in 0..=n.len(){if p[i]==b'*'{dp[i+1][j]=dp[i][j] || (j>0 && dp[i+1][j-1]);}else if j>0 && (p[i]==b'?' || p[i]==n[j-1]) {dp[i+1][j]=dp[i][j-1];}}}dp[p.len()][n.len()]
}
fn glob_match(pattern:&[&str],path:&[&str])->bool {
    let mut dp=vec![vec![false;path.len()+1];pattern.len()+1];dp[0][0]=true;
    for i in 0..pattern.len(){for j in 0..=path.len(){if pattern[i]=="**"{dp[i+1][j]=dp[i][j] || (j>0 && dp[i+1][j-1]);}else if j>0 && component_match(pattern[i],path[j-1]){dp[i+1][j]=dp[i][j-1];}}}dp[pattern.len()][path.len()]
}
#[cfg(test)] mod tests {
    use super::*;
    #[test] fn portable_names_and_paths(){for n in ["CON","aux.txt","LPT1","a.","..","a b","é"]{assert!(!name_valid(n));}for p in ["/a","a//b","../a","a\\b","C:/a"]{assert!(components(p).is_err());}assert!(components("src/A.cc").is_ok());}
    #[test] fn glob_semantics(){assert!(glob_match(&["**","*.cc"],&["src","x.cc"]));assert!(glob_match(&["**","*.cc"],&["x.cc"]));assert!(!glob_match(&["*"],&["a","b"]));assert!(component_match("a?*","abc"));assert!(!component_match("a?","abc"));}
    #[test] fn canonical_and_unknown_fields(){let d=Directory{protocol:PROTOCOL.into(),entries:vec![]};assert_eq!(canonical(&d).unwrap(),b"{\"entries\":[],\"protocol\":\"pbe-source-tree/v1\"}");assert!(serde_json::from_str::<Directory>(r#"{"entries":[],"protocol":"x","extra":1}"#).is_err());}
}
