//! Bounded real-file I/O workers. No database or semantic state lives here.
use std::{io::Read,path::PathBuf,sync::{Arc,Mutex,atomic::{AtomicBool,AtomicU64,Ordering},mpsc::{self,Receiver,SyncSender,TryRecvError,TrySendError}},thread::{self,JoinHandle},time::{Duration,Instant}};
use sha2::{Digest,Sha256};
pub struct Completion{pub id:i64,pub generation:i64,pub result:Result<i64,String>}
struct Job{id:i64,generation:i64}
pub struct Pool{send:Option<SyncSender<Job>>,recv:Receiver<Completion>,cancel:Arc<AtomicBool>,handles:Vec<JoinHandle<()>>,pub completed:Arc<AtomicU64>,pub peak:Arc<AtomicU64>}
impl Pool{
 pub fn new(workers:usize,path:PathBuf,delay_ms:u64,cpu_iterations:u64)->Self{
  let(send,recv)=mpsc::sync_channel::<Job>(workers*2);let recv=Arc::new(Mutex::new(recv));let(done,result)=mpsc::sync_channel(workers*2);let cancel=Arc::new(AtomicBool::new(false));let completed=Arc::new(AtomicU64::new(0));let active=Arc::new(AtomicU64::new(0));let peak=Arc::new(AtomicU64::new(0));let mut handles=Vec::new();
  for _ in 0..workers{let recv=recv.clone();let done=done.clone();let cancel=cancel.clone();let path=path.clone();let completed=completed.clone();let active=active.clone();let peak=peak.clone();
   handles.push(thread::spawn(move||{loop{
    let job=match recv.lock().unwrap().recv(){Ok(job)=>job,Err(_)=>break};if cancel.load(Ordering::Acquire){break;}
    let running=active.fetch_add(1,Ordering::Relaxed)+1;peak.fetch_max(running,Ordering::Relaxed);
    let value=(||->Result<i64,String>{let mut bytes=[0u8;32];let mut file=std::fs::File::open(&path).map_err(|e|e.to_string())?;file.read_exact(&mut bytes).map_err(|e|e.to_string())?;if bytes!=[17;32]{return Err("async input integrity mismatch".into());}
     let until=Instant::now()+Duration::from_millis(delay_ms);while Instant::now()<until{if cancel.load(Ordering::Acquire){return Err("cancelled".into());}thread::sleep(Duration::from_millis(1));}
     for _ in 0..cpu_iterations{if cancel.load(Ordering::Acquire){return Err("cancelled".into());}bytes=Sha256::digest(std::hint::black_box(bytes)).into();}std::hint::black_box(bytes);Ok(1)})();
    active.fetch_sub(1,Ordering::Relaxed);if cancel.load(Ordering::Acquire){break;}completed.fetch_add(1,Ordering::Relaxed);let mut message=Completion{id:job.id,generation:job.generation,result:value};
    loop{match done.try_send(message){Ok(())=>break,Err(TrySendError::Disconnected(_))=>return,Err(TrySendError::Full(m))=>{message=m;if cancel.load(Ordering::Acquire){return;}thread::yield_now();}}}
   }}));
  }
  Self{send:Some(send),recv:result,cancel,handles,completed,peak}
 }
 pub fn submit(&self,id:i64,generation:i64)->bool{match self.send.as_ref().unwrap().try_send(Job{id,generation}){Ok(())=>true,Err(TrySendError::Full(_))=>false,Err(TrySendError::Disconnected(_))=>false}}
 pub fn poll(&self)->Option<Completion>{match self.recv.try_recv(){Ok(v)=>Some(v),Err(TryRecvError::Empty|TryRecvError::Disconnected)=>None}}
 pub fn wait(&self)->Option<Completion>{self.recv.recv_timeout(Duration::from_millis(100)).ok()}
 pub fn stop(&self){self.cancel.store(true,Ordering::Release);}
}
impl Drop for Pool{fn drop(&mut self){self.stop();self.send.take();for handle in self.handles.drain(..){let _=handle.join();}}}
