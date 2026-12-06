//! Proof-only orchestration; independent Python replay verifies deterministic receipts.
use anyhow::{ensure,Context,Result};
use serde_json::{json,Value};
use sha2::{Digest,Sha256};
use std::{sync::{Arc,Barrier,atomic::{AtomicU64,Ordering}},time::Instant};
use crate::budget::{Ledger,Lease,OwnedBytes,ATOMIC};

fn next(x:&mut u64)->u64{*x=x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);*x}
fn model(c:&Value)->Result<Value>{
 let seeds=c["seeds"].as_u64().unwrap_or(10000);ensure!(seeds>=10000&&seeds<=100000,"model seed bound");let mut hash=Sha256::new();let mut accepted=0u64;let mut denied=0u64;
 for seed in 0..seeds{
  let ledger=Ledger::new(4096,true);let mut slots:[Option<Lease>;8]=std::array::from_fn(|_|None);let mut rng=seed+1;
  for step in 0..64u64{
   let op=next(&mut rng)%3;let slot=(next(&mut rng)%8)as usize;let amount=next(&mut rng)%6145;let mut ok=0u64;
   if op==0{slots[slot].take();ok=1;}
   else if slots[slot].is_none(){match ledger.take(ATOMIC,amount,amount){Ok(lease)=>{slots[slot]=Some(lease);accepted+=1;ok=1;},Err(_)=>denied+=1}}
   for value in [seed,step,op,slot as u64,amount,ok,ledger.used()]{hash.update(value.to_le_bytes());}
   ensure!(ledger.used()<=4096,"model bound");
  }drop(slots);ensure!(ledger.used()==0,"model leaked lease");
 }
 let retained=Ledger::new(4096,true);let owner=Arc::new(OwnedBytes::new(&retained,1024,17)?);let borrow=owner.clone();drop(owner);ensure!(retained.used()==1024&&borrow.iter().all(|b|*b==17),"borrow lost ownership");drop(borrow);ensure!(retained.used()==0,"last borrow leak");
 let rollback=Ledger::new(4096,true);let failure=(||->Result<()>{let _guard=rollback.take(ATOMIC,4096,4096)?;let _impossible=rollback.take(ATOMIC,1,1)?;Ok(())})();ensure!(failure.is_err()&&rollback.used()==0,"failed acquire leaked ancestor");
 let overflow=Ledger::new(u64::MAX,true);let guard=overflow.take(ATOMIC,u64::MAX,0)?;ensure!(overflow.take(ATOMIC,1,0).is_err(),"overflow accepted");drop(guard);ensure!(overflow.used()==0,"overflow rollback");
 let control=Ledger::new(4096,false);let guard=control.take(ATOMIC,4097,0)?;ensure!(control.used()>control.cap,"observe control did not expose over-admission");drop(guard);
 let mut contention=Vec::new();
 for _ in 0..64{let ledger=Ledger::new(1024,true);let start=Arc::new(Barrier::new(17));let held=Arc::new(Barrier::new(17));let release=Arc::new(Barrier::new(17));let admitted=Arc::new(AtomicU64::new(0));let mut threads=Vec::new();
  for _ in 0..16{let l=ledger.clone();let a=start.clone();let b=held.clone();let c=release.clone();let n=admitted.clone();threads.push(std::thread::spawn(move||{a.wait();let lease=l.take(ATOMIC,256,256).ok();if lease.is_some(){n.fetch_add(1,Ordering::Relaxed);}b.wait();c.wait();drop(lease);}));}
  start.wait();held.wait();let before=ledger.used();let successes=admitted.load(Ordering::Relaxed);release.wait();for t in threads{t.join().unwrap();}ensure!(before==1024&&successes==4&&ledger.used()==0,"contended admission mismatch");contention.push(json!({"admitted":successes,"held_bytes":before,"after":ledger.used()}));
 }
 Ok(json!({"seeds":seeds,"steps":seeds*64,"accepted":accepted,"denied":denied,"trace_sha256":hash.finalize().iter().map(|b|format!("{b:02x}")).collect::<String>(),"retained_borrow":true,"error_rollback":true,"overflow":true,"observe_negative_control":true,"contention":contention}))
}
fn stress(c:&Value)->Result<Value>{
 use std::{fs::{self,OpenOptions},io::{BufWriter,Write},path::Path};
 let ledger=crate::budget::initialize(c)?;let seeds=c["seeds"].as_u64().unwrap_or(10000);ensure!((1..=100000).contains(&seeds),"stress seed bound");
 let dir=Path::new(c["path"].as_str().context("stress path")?);let store=dir.join("store");let source=dir.join("input.txt");
 let mut f=OpenOptions::new().create_new(true).write(true).open(&source)?;f.write_all(b"7\n")?;drop(f);
 crate::budget::run(&json!({"action":"init","path":store,"quota":128<<20}))?;
 let mut contexts=Vec::new();let mut published=[false;14];
 for shape in ["io","hot-io"]{for count in 1..=7{let v=crate::budget::run(&json!({"action":"seal","path":store,"source":source,"shape":shape,"count":count}))?;contexts.push(v["result"]["context"].clone());}}
 fs::remove_file(source)?;
 let receipt=dir.join("schedules.jsonl");let mut output=BufWriter::new(OpenOptions::new().create_new(true).write(true).open(&receipt)?);let mut hash=Sha256::new();let mut max_peak=0;let mut max_rust=0;let mut max_sql=0;
 for seed in 0..seeds{
  let mut rng=seed+1;let shape=if seed%2==0{"io"}else{"hot-io"};let count=(next(&mut rng)>>32)%7+1;let workers=[1,4,8,16][((next(&mut rng)>>32)%4)as usize];let requests=[1,2,4,16,64][((next(&mut rng)>>32)%5)as usize];let delay=(next(&mut rng)>>32)%3;
  let mode=seed%3;let index=if shape=="io"{count-1}else{count+6}as usize;let context=&contexts[index];
  if published[index]{crate::budget::run(&json!({"action":"unbind","path":store,"context":context}))?;published[index]=false;}
  let config=json!({"action":"build","path":store,"context":context,"workers":workers,"requests":requests,"io_delay_ms":delay,"cancel_at":if mode==0{0}else if shape=="io"{2}else{4},"cancel_all":mode==2});
  let value=crate::budget::run(&config)?;let result=&value["result"];let cancelled=mode==2||(mode==1&&requests==1);ensure!(result["hit"]==false&&result["published"]==!cancelled,"stress publication mismatch");published[index]=!cancelled;
  let observation=crate::budget::snapshot();let last=&observation["last_operation"];ensure!(ledger.used()==crate::budget::BASE,"stress retained lease");
  max_peak=max_peak.max(last["peak_charged_bytes"].as_u64().unwrap());max_rust=max_rust.max(last["rust"]["rust_peak_bytes"].as_u64().unwrap());max_sql=max_sql.max(last["sqlite_peak_bytes"].as_u64().unwrap());
  let row=json!({"seed":seed,"shape":shape,"count":count,"workers":workers,"requests":requests,"delay_ms":delay,"mode":mode,"context":context,"result":result,"budget":last});let bytes=serde_json::to_vec(&row)?;hash.update(&bytes);hash.update(b"\n");output.write_all(&bytes)?;output.write_all(b"\n")?;
 }
 output.flush()?;output.get_ref().sync_all()?;
 Ok(json!({"seeds":seeds,"receipt_sha256":hash.finalize().iter().map(|b|format!("{b:02x}")).collect::<String>(),"max_peak_charged_bytes":max_peak,"max_rust_bytes":max_rust,"max_sqlite_bytes":max_sql,"same_process":true,"final_budget":ledger.snapshot()}))
}
fn workers(c:&Value)->Result<Value>{
 use std::{fs::OpenOptions,io::Write,path::Path};
 let ledger=crate::budget::initialize(c)?;let path=Path::new(c["path"].as_str().context("worker probe path")?).join("payload");let bytes=vec![17u8;1<<20];let mut f=OpenOptions::new().create_new(true).write(true).open(&path)?;f.write_all(&bytes)?;drop(f);let digest:[u8;32]=Sha256::digest(&bytes).into();drop(bytes);
 let mut rows=Vec::new();
 for count in [1,4,8,16]{for mode in ["valid","checksum","short","missing"]{
  let mut input=crate::async_workers::CasInput{path:path.clone(),offset:0,length:1<<20,digest};match mode{"checksum"=>input.digest[0]^=1,"short"=>input.offset=1,"missing"=>input.path=path.with_extension("missing"),_=>{}}
  let pool=crate::async_workers::Pool::new_cas(count,input,0,0)?;let held=ledger.used();ensure!(held>crate::budget::BASE,"worker reservation missing");ensure!(pool.submit(0,1),"probe submit");let began=Instant::now();let message=loop{if let Some(v)=pool.wait(){break v;}ensure!(began.elapsed().as_secs()<5,"worker completion deadline");};let ok=message.result.is_ok();let error=message.result.err();ensure!(ok==(mode=="valid"),"worker input verification mismatch");drop(pool);ensure!(ledger.used()==crate::budget::BASE,"worker failure retains lease");rows.push(json!({"workers":count,"mode":mode,"ok":ok,"error":error,"held_bytes":held,"after_bytes":ledger.used()}));
 }}
 Ok(json!({"rows":rows,"maximum_payload_bytes":1<<20,"final_budget":ledger.snapshot()}))
}
pub fn run(c:&Value)->Result<Value>{let start=Instant::now();let action=c["action"].as_str().context("probe action")?;let result=match action{"model"=>model(c)?,"stress"=>stress(c)?,"workers"=>workers(c)?,_=>anyhow::bail!("unknown budget probe")};Ok(json!({"result":result,"wall_ns":start.elapsed().as_nanos()as u64}))}
