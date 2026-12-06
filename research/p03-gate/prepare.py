import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['pg0']);a=p.parse_args();base=Path(a.root)
dest=base/('p03-gate-source-'+a.version);shutil.copytree(base/'build-v9/source',dest)
q=dest/'src/storage.rs';s=q.read_text()
def change(old,new):
 global s
 assert s.count(old)==1,old;s=s.replace(old,new)
helper='''
use std::sync::atomic::{AtomicU64,Ordering};
use std::time::Instant;
static PROFILE_NS:[AtomicU64;4]=[const{AtomicU64::new(0)};4];
static PROFILE_COUNT:[AtomicU64;4]=[const{AtomicU64::new(0)};4];
fn profile_add(i:usize,t:Instant){PROFILE_NS[i].fetch_add(t.elapsed().as_nanos()as u64,Ordering::Relaxed);PROFILE_COUNT[i].fetch_add(1,Ordering::Relaxed);}
struct Profile(usize,Instant);
impl Drop for Profile{fn drop(&mut self){profile_add(self.0,self.1);}}
fn profile()->Value{let names=["index","metadata","pack_read","checksum"];let mut out=serde_json::Map::new();for(i,name)in names.iter().enumerate(){out.insert(name.to_string(),json!({"ns":PROFILE_NS[i].load(Ordering::Relaxed),"count":PROFILE_COUNT[i].load(Ordering::Relaxed)}));}Value::Object(out)}
'''
change('pub const CF:',helper+'\npub const CF:')
change('pub fn get(&self,cf:usize,key:&[u8])->Result<Option<Vec<u8>>>{Ok(match self {','pub fn get(&self,cf:usize,key:&[u8])->Result<Option<Vec<u8>>>{let _profile=Profile(0,Instant::now());Ok(match self {')
old='ensure!(off.checked_add(len as u64).is_some_and(|end|end<=file.metadata().map(|m|m.len()).unwrap_or(0)),"Corrupt: pack bounds");'
change(old,'let clock=Instant::now();'+old+'profile_add(1,clock);')
change('let mut value=vec![0;len];let mut done=0;while done<len{','let clock=Instant::now();let mut value=vec![0;len];let mut done=0;while done<len{')
change('}self.pack_read_bytes+=len as u64;','}profile_add(2,clock);self.pack_read_bytes+=len as u64;')
change('ensure!(&Sha256::digest(&value)[..]==&loc[16..],"Corrupt: pack checksum");Ok(value)','let clock=Instant::now();ensure!(&Sha256::digest(&value)[..]==&loc[16..],"Corrupt: pack checksum");profile_add(3,clock);Ok(value)')
change('json!({"memory":self.backend.memory()?,','json!({"profile":profile(),"memory":self.backend.memory()?,')
q.write_text(s,encoding='utf-8',newline='\n')
receipt=dict(parent='build-v9/source',version=a.version,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('p03-gate-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
