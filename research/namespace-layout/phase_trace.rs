use std::sync::atomic::{AtomicU64,Ordering};
use std::time::Instant;
const N:usize=12;
static TOTAL:[AtomicU64;N]=[const{AtomicU64::new(0)};N];
static COUNT:[AtomicU64;N]=[const{AtomicU64::new(0)};N];
static MAX:[AtomicU64;N]=[const{AtomicU64::new(0)};N];
pub fn add(i:usize,start:Instant){let ns=start.elapsed().as_nanos()as u64;TOTAL[i].fetch_add(ns,Ordering::Relaxed);COUNT[i].fetch_add(1,Ordering::Relaxed);MAX[i].fetch_max(ns,Ordering::Relaxed);}
pub struct Scope(usize,Instant);
impl Scope{pub fn new(i:usize)->Self{Self(i,Instant::now())}}
impl Drop for Scope{fn drop(&mut self){add(self.0,self.1);}}
pub fn value()->serde_json::Value{
 let names=["put_total","put_prepare","put_lookup","cas_admit","cas_checkpoint","pack_write","pack_sync","index_apply","index_commit","namespace_work","namespace_publish","store_close"];
 let mut out=serde_json::Map::new();for(i,name)in names.iter().enumerate(){out.insert(name.to_string(),serde_json::json!({"ns":TOTAL[i].load(Ordering::Relaxed),"count":COUNT[i].load(Ordering::Relaxed),"max_ns":MAX[i].load(Ordering::Relaxed)}));}serde_json::Value::Object(out)
}
