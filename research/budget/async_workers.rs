//! Existing bounded worker protocol, with an admitted CAS-pack input variant.
use std::{io::Read,path::PathBuf,sync::{Arc,Mutex,atomic::{AtomicBool,AtomicU64,Ordering},mpsc::{self,Receiver,SyncSender,TryRecvError,TrySendError}},thread::{self,JoinHandle},time::{Duration,Instant}};
use anyhow::{ensure,Result};
use sha2::{Digest,Sha256};
pub struct Completion{pub id:i64,pub generation:i64,pub result:std::result::Result<i64,String>}
struct Job{id:i64,generation:i64}
#[derive(Clone)]pub struct CasInput{pub path:PathBuf,pub offset:u64,pub length:usize,pub digest:[u8;32]}
#[derive(Clone)]enum Input{Raw(PathBuf),Cas(CasInput)}
impl Input{
 fn read(&self)->std::result::Result<[u8;32],String>{
  match self{
   Self::Raw(path)=>{let mut b=[0u8;32];let mut f=std::fs::File::open(path).map_err(|e|e.to_string())?;f.read_exact(&mut b).map_err(|e|e.to_string())?;if b!=[17;32]{return Err("async input integrity mismatch".into());}Ok(b)},
   Self::Cas(input)=>{
    let f=std::fs::File::open(&input.path).map_err(|e|e.to_string())?;let mut b=Vec::new();b.try_reserve_exact(input.length).map_err(|_|"ResourceExhausted: worker buffer".to_string())?;b.resize(input.length,0);let mut done=0;
    while done<b.len(){
     #[cfg(windows)]let n={use std::os::windows::fs::FileExt;f.seek_read(&mut b[done..],input.offset+done as u64)}.map_err(|e|e.to_string())?;
     #[cfg(unix)]let n={use std::os::unix::fs::FileExt;f.read_at(&mut b[done..],input.offset+done as u64)}.map_err(|e|e.to_string())?;
     if n==0{return Err("Unavailable: short CAS worker input".into());}done+=n;
    }
    let hash:[u8;32]=Sha256::digest(&b).into();if hash!=input.digest{return Err("Corrupt: CAS worker checksum".into());}Ok(hash)
   }
  }
 }
}
pub struct Pool{send:Option<SyncSender<Job>>,recv:Receiver<Completion>,cancel:Arc<AtomicBool>,handles:Vec<JoinHandle<()>>,pub completed:Arc<AtomicU64>,pub peak:Arc<AtomicU64>,_reservation:Option<crate::budget::Lease>}
impl Pool{
 pub fn new(workers:usize,path:PathBuf,delay_ms:u64,cpu_iterations:u64)->Self{Self::start(workers,Input::Raw(path),delay_ms,cpu_iterations,None).expect("worker spawn")}
 pub fn new_cas(workers:usize,input:CasInput,delay_ms:u64,cpu_iterations:u64)->Result<Self>{
  ensure!(input.length<=1<<20&&input.offset.checked_add(input.length as u64).is_some(),"invalid CAS input bounds");
  let lease=crate::budget::enter_workers(workers,input.length)?;Self::start(workers,Input::Cas(input),delay_ms,cpu_iterations,Some(lease))
 }
 fn start(workers:usize,input:Input,delay_ms:u64,cpu_iterations:u64,reservation:Option<crate::budget::Lease>)->Result<Self>{
  let admitted=reservation.is_some();let(send,recv)=mpsc::sync_channel::<Job>(workers*2);let recv=Arc::new(Mutex::new(recv));let(done,result)=mpsc::sync_channel(workers*2);let cancel=Arc::new(AtomicBool::new(false));let completed=Arc::new(AtomicU64::new(0));let active=Arc::new(AtomicU64::new(0));let peak=Arc::new(AtomicU64::new(0));
  // Construct before spawning: failure after any spawn drops/joins this owner.
  let mut pool=Self{send:Some(send),recv:result,cancel:cancel.clone(),handles:Vec::new(),completed:completed.clone(),peak:peak.clone(),_reservation:reservation};
  for _ in 0..workers{let recv=recv.clone();let done=done.clone();let cancel=cancel.clone();let input=input.clone();let completed=completed.clone();let active=active.clone();let peak=peak.clone();
   let mut builder=thread::Builder::new();if admitted{builder=builder.stack_size(512<<10);}
   pool.handles.push(builder.spawn(move||{loop{
    let job=match recv.lock().unwrap().recv(){Ok(job)=>job,Err(_)=>break};if cancel.load(Ordering::Acquire){break;}
    let running=active.fetch_add(1,Ordering::Relaxed)+1;peak.fetch_max(running,Ordering::Relaxed);
    let value=(||->std::result::Result<i64,String>{let mut bytes=input.read()?;
     let until=Instant::now()+Duration::from_millis(delay_ms);while Instant::now()<until{if cancel.load(Ordering::Acquire){return Err("cancelled".into());}thread::sleep(Duration::from_millis(1));}
     for _ in 0..cpu_iterations{if cancel.load(Ordering::Acquire){return Err("cancelled".into());}bytes=Sha256::digest(std::hint::black_box(bytes)).into();}std::hint::black_box(bytes);Ok(1)})();
    active.fetch_sub(1,Ordering::Relaxed);if cancel.load(Ordering::Acquire){break;}completed.fetch_add(1,Ordering::Relaxed);let mut message=Completion{id:job.id,generation:job.generation,result:value};
    loop{match done.try_send(message){Ok(())=>break,Err(TrySendError::Disconnected(_))=>return,Err(TrySendError::Full(m))=>{message=m;if cancel.load(Ordering::Acquire){return;}thread::yield_now();}}}
   }})?);
  }Ok(pool)
 }
 pub fn submit(&self,id:i64,generation:i64)->bool{match self.send.as_ref().unwrap().try_send(Job{id,generation}){Ok(())=>true,Err(TrySendError::Full(_))=>false,Err(TrySendError::Disconnected(_))=>false}}
 pub fn poll(&self)->Option<Completion>{match self.recv.try_recv(){Ok(v)=>Some(v),Err(TryRecvError::Empty|TryRecvError::Disconnected)=>None}}
 pub fn wait(&self)->Option<Completion>{self.recv.recv_timeout(Duration::from_millis(100)).ok()}
 pub fn stop(&self){self.cancel.store(true,Ordering::Release);}
}
impl Drop for Pool{fn drop(&mut self){self.stop();self.send.take();for handle in self.handles.drain(..){let _=handle.join();}}}
