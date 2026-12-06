//! Coarse work-unit reservations. System allocator and SQLite remain the allocators.
use anyhow::{bail,ensure,Context,Result};
use serde_json::{json,Value};
use std::{fs::File,io::{Read,BufRead},ops::Deref,path::Path,sync::{Arc,Mutex,OnceLock}};

pub const M:u64=1<<20;
pub const BASE:u64=12*M;
const N:usize=8;
pub const RUNTIME:usize=0;
pub const OVERHEAD:usize=1;
pub const SQLITE:usize=2;
pub const STORE:usize=3;
pub const EVALUATOR:usize=4;
pub const WORKERS:usize=5;
pub const ATOMIC:usize=6;
pub const PRESSURE:usize=7;
const NAMES:[&str;N]=["runtime","platform_overhead","sqlite","store_scratch","evaluator","workers","atomic","pressure"];

#[derive(Clone,Copy)]
struct State{used:u64,peak:u64,heap:u64,heap_peak:u64,owners:[u64;N],owner_peaks:[u64;N],active:u64,denied:u64,acquired:u64,released:u64}
pub struct Ledger{pub cap:u64,pub enforce:bool,state:Mutex<State>}
pub struct Lease{ledger:Arc<Ledger>,owner:usize,bytes:u64,heap:u64}
impl Ledger{
 pub fn new(cap:u64,enforce:bool)->Arc<Self>{Arc::new(Self{cap,enforce,state:Mutex::new(State{used:0,peak:0,heap:0,heap_peak:0,owners:[0;N],owner_peaks:[0;N],active:0,denied:0,acquired:0,released:0})})}
 pub fn take(self:&Arc<Self>,owner:usize,bytes:u64,heap:u64)->Result<Lease>{
  ensure!(owner<N&&heap<=bytes,"invalid reservation");let mut s=self.state.lock().unwrap();
  let next=s.used.checked_add(bytes);let h=s.heap.checked_add(heap);
  if next.is_none()||h.is_none()||self.enforce&&next.unwrap()>self.cap{s.denied+=1;bail!("ResourceExhausted: RAM admission owner={} requested={} used={} cap={}",NAMES[owner],bytes,s.used,self.cap);}
  s.used=next.unwrap();s.peak=s.peak.max(s.used);s.heap=h.unwrap();s.heap_peak=s.heap_peak.max(s.heap);
  s.owners[owner]+=bytes;s.owner_peaks[owner]=s.owner_peaks[owner].max(s.owners[owner]);s.active+=1;s.acquired+=1;
  Ok(Lease{ledger:self.clone(),owner,bytes,heap})
 }
 pub fn used(&self)->u64{self.state.lock().unwrap().used}
 pub fn snapshot(&self)->Value{let s=*self.state.lock().unwrap();json!({"cap_bytes":self.cap,"enforced":self.enforce,"charged_bytes":s.used,"peak_charged_bytes":s.peak,"heap_window_bytes":s.heap,"peak_heap_window_bytes":s.heap_peak,"active_leases":s.active,"denied":s.denied,"acquired":s.acquired,"released":s.released,"owners":NAMES.iter().enumerate().map(|(i,k)|((*k).to_string(),s.owners[i])).collect::<std::collections::BTreeMap<_,_>>(),"owner_peaks":NAMES.iter().enumerate().map(|(i,k)|((*k).to_string(),s.owner_peaks[i])).collect::<std::collections::BTreeMap<_,_>>()})}
 fn reset_peaks(&self){let mut s=self.state.lock().unwrap();s.peak=s.used;s.heap_peak=s.heap;s.owner_peaks=s.owners;}
}
impl Drop for Lease{fn drop(&mut self){let mut s=self.ledger.state.lock().unwrap();s.used=s.used.checked_sub(self.bytes).unwrap();s.heap=s.heap.checked_sub(self.heap).unwrap();s.owners[self.owner]=s.owners[self.owner].checked_sub(self.bytes).unwrap();s.active-=1;s.released+=1;}}

pub struct OwnedBytes{bytes:Vec<u8>,_lease:Lease}
impl OwnedBytes{
 pub fn new(ledger:&Arc<Ledger>,len:usize,value:u8)->Result<Self>{
  let lease=ledger.take(ATOMIC,len as u64,len as u64)?;let mut bytes=Vec::new();
  bytes.try_reserve_exact(len).context("ResourceExhausted: fallible byte allocation")?;
  ensure!(bytes.capacity()==len,"allocator capacity exceeds reservation");bytes.resize(len,value);Ok(Self{bytes,_lease:lease})
 }
}
impl Deref for OwnedBytes{type Target=[u8];fn deref(&self)->&[u8]{&self.bytes}}

struct Global{ledger:Arc<Ledger>,_runtime:Lease,_overhead:Lease,last:Mutex<Value>}
static GLOBAL:OnceLock<Global>=OnceLock::new();
pub fn initialize(c:&Value)->Result<&'static Arc<Ledger>>{
 if let Some(g)=GLOBAL.get(){if let Some(b)=c["ram_mib"].as_u64(){ensure!(g.ledger.cap==b*M,"RAM profile cannot change within a process");}if let Some(mode)=c["budget_mode"].as_str(){ensure!(g.ledger.enforce==(mode!="observe"),"budget mode cannot change within a process");}return Ok(&g.ledger);}
 let mib=c["ram_mib"].as_u64().unwrap_or(128);ensure!([64,128,256,512].contains(&mib),"unsupported RAM profile");
 let mode=c["budget_mode"].as_str().unwrap_or("enforce");ensure!(matches!(mode,"enforce"|"observe"),"unsupported budget mode");
 let ledger=Ledger::new(mib*M,mode=="enforce");let runtime=ledger.take(RUNTIME,4*M,4*M)?;let overhead=ledger.take(OVERHEAD,8*M,0)?;
 unsafe{rusqlite::ffi::sqlite3_hard_heap_limit64(if ledger.enforce{(ledger.cap/4)as i64}else{0});}
 GLOBAL.set(Global{ledger,_runtime:runtime,_overhead:overhead,last:Mutex::new(Value::Null)}).map_err(|_|anyhow::anyhow!("budget initialized concurrently"))?;
 Ok(&GLOBAL.get().unwrap().ledger)
}
pub fn ledger()->&'static Arc<Ledger>{&GLOBAL.get().expect("budget initialized before work").ledger}
pub fn enter_eval()->Result<Lease>{ledger().take(EVALUATOR,4*M,4*M)}
pub fn enter_workers(workers:usize,payload:usize)->Result<Lease>{
 ensure!([1,4,8,16].contains(&workers)&&payload<=1<<20,"invalid worker bounds");
 let heap=workers as u64*(payload as u64+65536);ledger().take(WORKERS,workers as u64*M+heap,heap)
}
pub fn atomic_limit()->u64{ledger().cap/8}
pub fn atomic(len:usize)->Result<OwnedBytes>{let g=GLOBAL.get().context("atomic allocation requires the admitted composition entry point")?;ensure!(len as u64<=g.ledger.cap/8,"ResourceExhausted: indivisible value exceeds atomic limit");OwnedBytes::new(&g.ledger,len,17)}

pub fn read_bounded(path:&Path,limit:usize)->Result<Vec<u8>>{
 let mut bytes=Vec::new();bytes.try_reserve_exact(limit+1).context("ResourceExhausted: input buffer")?;
 File::open(path)?.take((limit+1)as u64).read_to_end(&mut bytes)?;ensure!(bytes.len()<=limit,"ResourceExhausted: bounded input exceeded");Ok(bytes)
}
pub fn bounded_blob(row:&rusqlite::Row<'_>,index:usize,limit:usize)->rusqlite::Result<Vec<u8>>{
 let v=row.get_ref(index)?;let rusqlite::types::ValueRef::Blob(bytes)=v else{return Err(rusqlite::Error::InvalidColumnType(index,"bounded metadata".into(),v.data_type()))};
 if bytes.len()>limit{return Err(rusqlite::Error::FromSqlConversionFailure(index,v.data_type(),Box::new(std::io::Error::new(std::io::ErrorKind::InvalidData,"Corrupt: metadata exceeds bounded schema"))))}Ok(bytes.to_vec())
}
pub fn read_line(line:&mut String)->Result<usize>{
 let mut input=std::io::stdin().lock();let mut bytes=Vec::with_capacity(129);
 loop{let available=input.fill_buf()?;if available.is_empty(){break;}let n=available.iter().position(|b|*b==b'\n').map(|i|i+1).unwrap_or(available.len()).min(130-bytes.len());bytes.extend_from_slice(&available[..n]);input.consume(n);ensure!(bytes.len()<=128,"ResourceExhausted: control line");if bytes.last()==Some(&b'\n'){break;}}
 let n=bytes.len();*line=String::from_utf8(bytes)?;Ok(n)
}

pub fn run(c:&Value)->Result<Value>{
 let ledger=initialize(c)?;ensure!(ledger.used()==BASE,"previous operation retains a lease");ledger.reset_peaks();crate::accounting::reset_peak();unsafe{rusqlite::ffi::sqlite3_memory_highwater(1);}
 let result=(||->Result<Value>{
  let _pressure=ledger.take(PRESSURE,c["pressure_bytes"].as_u64().unwrap_or(0),0)?;
  let _db=ledger.take(SQLITE,ledger.cap/4,0)?;let _store=ledger.take(STORE,4*M,4*M)?;
  crate::composition::run(c)
 })();
 let rust=crate::accounting::snapshot();let native=unsafe{rusqlite::ffi::sqlite3_memory_used()};let native_peak=unsafe{rusqlite::ffi::sqlite3_memory_highwater(0)};
 let mut observation=ledger.snapshot();observation["rust"]=rust.clone();observation["sqlite_live_bytes"]=json!(native);observation["sqlite_peak_bytes"]=json!(native_peak);
 observation["result_ok"]=json!(result.is_ok());*GLOBAL.get().unwrap().last.lock().unwrap()=observation;
 ensure!(ledger.used()==BASE,"reservation leak after operation");
 if ledger.enforce{let h=ledger.state.lock().unwrap().heap_peak;ensure!(rust["rust_peak_bytes"].as_u64().unwrap()<=h,"ResourceExhausted: Rust heap exceeded admitted envelope");ensure!(native_peak>=0&&native_peak as u64<=ledger.cap/4,"native SQLite exceeded admission");}
 ensure!(native==0,"SQLite connection/allocation retained after operation");
 result.map_err(|e|{if e.chain().any(|cause|matches!(cause.downcast_ref::<rusqlite::Error>(),Some(rusqlite::Error::SqliteFailure(code,_)) if code.code==rusqlite::ErrorCode::OutOfMemory)){anyhow::anyhow!("ResourceExhausted: SQLite hard heap limit: {e:#}")}else{e}})
}
pub fn snapshot()->Value{GLOBAL.get().map(|g|json!({"ledger":g.ledger.snapshot(),"last_operation":*g.last.lock().unwrap(),"scope":"coarse finite-composition reservations; actual Rust/SQLite and OS RSS checked separately"})).unwrap_or(Value::Null)}

pub fn session(c:&Value)->Result<Value>{
 initialize(c)?;let commands=c["commands"].as_array().context("commands")?;ensure!(commands.len()<=64,"session command bound");let mut rows=Vec::new();
 for command in commands{let result=run(command);let ok=result.is_ok();let error=result.as_ref().err().map(|e|format!("{e:#}"));ensure!(ok!=command["expect_error"].as_bool().unwrap_or(false),"unexpected session result: {error:?}");rows.push(json!({"ok":ok,"result":result.ok(),"error":error,"budget":snapshot()}));}
 Ok(json!({"rows":rows,"same_process":true}))
}
