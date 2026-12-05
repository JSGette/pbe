//! Bounded real submitter threads; one explicitly configured DB actor.
use anyhow::{ensure,Result};use serde_json::{json,Value};use std::{collections::BTreeMap,sync::mpsc,thread,time::Instant};
use crate::storage::{key,payload,Store};
pub fn run(store:&mut Store,c:&Value)->Result<Value>{
 let workers=c["submitters"].as_u64().unwrap_or(1)as usize;let count=c["count"].as_u64().unwrap_or(1000);let inventory=c["inventory"].as_u64().unwrap_or(10000);let write_pct=c["write_pct"].as_u64().unwrap_or(5);
 ensure!(workers>0&&workers<=64&&count>0&&inventory>0&&write_pct<=100,"invalid submitter profile");
 let(tx,rx)=mpsc::sync_channel::<(u64,bool,mpsc::SyncSender<bool>)>(workers);let mut handles=Vec::new();let begin=Instant::now();
 for lane in 0..workers{let tx=tx.clone();handles.push(thread::spawn(move||{let mut times=Vec::new();let mut rng=42+lane as u64;
  for i in (lane as u64..count).step_by(workers){rng=rng.wrapping_mul(6364136223846793005).wrapping_add(1);let id=rng%inventory;let writing=i%100<write_pct;let(reply,wait)=mpsc::sync_channel(1);let start=Instant::now();if tx.send((id,writing,reply)).is_err(){break;}if !wait.recv().unwrap_or(false){break;}times.push(start.elapsed().as_nanos()as u64);}times}));}
 drop(tx);let mut versions=BTreeMap::new();let mut serial=0u64;let mut writes=0u64;
 for(id,write,reply)in rx{serial+=1;let result=(||->Result<()>{if write{let value=payload(id,32,serial);store.publish(&[(key(id),value)],&[])?;versions.insert(id,serial);writes+=1;}else{let expected=payload(id,32,*versions.get(&id).unwrap_or(&0));ensure!(store.get(&key(id))?==Some(expected),"serialized mixed trace oracle mismatch");}Ok(())})();let _=reply.send(result.is_ok());result?;}
 let mut samples=Vec::new();for h in handles{samples.extend(h.join().unwrap());}ensure!(serial==count&&samples.len()==count as usize,"lost submitted request");samples.sort_unstable();
 Ok(json!({"wall_ns":begin.elapsed().as_nanos()as u64,"submitters":workers,"db_actors":1,"writes":writes,"reads":count-writes,"client_p50_ns":samples[(samples.len()-1)/2],"client_p95_ns":samples[((samples.len()as f64*0.95).ceil()as usize)-1],"queue_capacity":workers,"oracle_keys":versions.len()}))
}
