use anyhow::{bail,ensure,Result};
use serde_json::{json,Value};
use std::{path::Path,time::Instant};
use crate::storage::{key,payload,Store};
fn number(c:&Value,k:&str,d:u64)->u64{c[k].as_u64().unwrap_or(d)}
fn string<'a>(c:&'a Value,k:&str,d:&'a str)->&'a str{c[k].as_str().unwrap_or(d)}
fn quantiles(mut ns:Vec<u64>)->Value{ns.sort_unstable();if ns.is_empty(){return json!({});}let n=ns.len();json!({"n":n,"p50_ns":ns[(n-1)/2],"p95_ns":ns[((n as f64*0.95).ceil()as usize).saturating_sub(1)],"p99_ns":ns[((n as f64*0.99).ceil()as usize).saturating_sub(1)],"max_ns":ns[n-1]})}
fn size(id:u64,mode:&str)->usize{if mode=="mixed"{match id%100{0=>65536,1..=9=>1024,10..=29=>128,_=>32}}else{mode.parse().unwrap_or(32)}}
fn uniform(rng:&mut u64)->f64{*rng=rng.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);((*rng>>11)as f64+0.5)/((1u64<<53)as f64)}
// Rejection sample discrete k^-s using integrated power-law bins as proposal.
fn zipf(rng:&mut u64,n:u64,s:f64)->u64{if n<=1{return 0;}let power=1.0-s;let top=((n+1)as f64).powf(power);let first=(2.0f64.powf(power)-1.0)/power;
 loop{let x=(1.0+uniform(rng)*(top-1.0)).powf(1.0/power);let k=(x.floor()as u64).clamp(1,n);let kf=k as f64;let mass=((kf+1.0).powf(power)-kf.powf(power))/power;
  if uniform(rng)<=kf.powf(-s)*first/mass{return k-1;}}
}
pub fn run(c:&Value)->Result<Value>{
 let mode=string(c,"op","read");let budget=number(c,"budget_mib",256)<<20;let count=number(c,"count",1000);let start=number(c,"start",0);let version=number(c,"version",0);
 if mode=="pin-file"{use std::{fs::OpenOptions,io::{Read,Write}};let dir=Path::new(string(c,"path",""));let pin=OpenOptions::new().read(true).write(true).open(dir.join("gc.lock"))?;fs2::FileExt::lock_shared(&pin)?;
  let mut old=std::fs::File::open(dir.join("pack-00000000.dat"))?;let mut expected=[0u8;32];old.read_exact(&mut expected)?;println!("{}",json!({"event":"pin-held"}));std::io::stdout().flush()?;let mut command=String::new();std::io::stdin().read_line(&mut command)?;
  use std::io::{Seek,SeekFrom};old.seek(SeekFrom::Start(0))?;let mut actual=[0u8;32];old.read_exact(&mut actual)?;ensure!(actual==expected,"relocation changed pinned bytes");return Ok(json!({"pinned_bytes_unchanged":true}));
 }
 let open=Instant::now();let mut store=Store::open(string(c,"backend","sqlite"),Path::new(string(c,"path","")),budget,number(c,"quota",u64::MAX))?;let open_ns=open.elapsed().as_nanos()as u64;
 let wall=Instant::now();let mut samples=Vec::new();let mut verified=0u64;let mut result=json!({});
 match mode{
  "ingest"=>{let batch=number(c,"batch",1024);ensure!(batch>0&&batch<=4096,"invalid batch");let profile=string(c,"sizes","32");let mut i=start;
   while i<start+count{let rows:Vec<_>=(i..(i+batch).min(start+count)).map(|id|(key(id),payload(id,size(id,profile),version))).collect();
    let t=Instant::now();store.publish(&rows,&[])?;samples.push(t.elapsed().as_nanos()as u64);i+=rows.len()as u64;}
   for id in [start,start+count/2,start+count-1]{ensure!(store.get(&key(id))?==Some(payload(id,size(id,profile),version)),"ingest oracle mismatch");verified+=1;}
  },
  "read"|"index-read"=>{let inventory=number(c,"inventory",count);let profile=string(c,"sizes","32");let distribution=string(c,"distribution","uniform");let mut rng=number(c,"seed",42);let mut check=0u64;
   for i in 0..count{rng=rng.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    let id=match distribution{"sequential"=>i%inventory,"zipf08"=>zipf(&mut rng,inventory,0.8),"zipf12"=>zipf(&mut rng,inventory,1.2),"hot80"=>if rng%10<8{(rng>>8)%inventory.min(1024)}else{(rng>>8)%inventory},"hot99"=>if rng%100<99{(rng>>8)%inventory.min(1024)}else{(rng>>8)%inventory},_=>rng%inventory};
    let t=Instant::now();if mode=="read"{let value=store.get(&key(id))?.ok_or_else(||anyhow::anyhow!("missing {id}"))?;samples.push(t.elapsed().as_nanos()as u64);ensure!(value==payload(id,size(id,profile),version),"payload oracle mismatch at {id}");check=check.wrapping_add(u64::from_le_bytes(value[..8].try_into()?));}
    else{let value=store.backend.get(0,&key(id))?.ok_or_else(||anyhow::anyhow!("missing {id}"))?;samples.push(t.elapsed().as_nanos()as u64);ensure!(value.len()==48,"locator size");check=check.wrapping_add(id);}
    verified+=1;
   }result["oracle_sum"]=json!(check);
  },
  "cursor"=>{let mut cursor=key(start);let mut rows_seen=0;let chunk=number(c,"batch",128)as usize;ensure!(chunk>0&&chunk<=4096,"cursor window");
   while rows_seen<count{let t=Instant::now();let rows=store.backend.range(0,&cursor,chunk.min((count-rows_seen)as usize))?;samples.push(t.elapsed().as_nanos()as u64);ensure!(!rows.is_empty(),"short cursor");
    for(k,_)in &rows{ensure!(*k==key(start+rows_seen),"cursor order");rows_seen+=1;verified+=1;}cursor=rows.last().unwrap().0.clone();cursor.push(0);}
  },
  "delete"=>{for base in (start..start+count).step_by(1024){let changes:Vec<_>=(base..(base+1024).min(start+count)).map(|i|(0,key(i),None)).collect();let t=Instant::now();store.backend.apply(&changes)?;samples.push(t.elapsed().as_nanos()as u64);}for i in [start,start+count-1]{ensure!(store.get(&key(i))?.is_none(),"delete oracle");verified+=1;}},
  "waits"=>{let fanout=number(c,"fanout",16);ensure!(fanout<=1000,"fanout");for parent in 0..count{let changes:Vec<_>=(0..fanout).map(|child|{let mut k=key(parent);k.extend(key(child));(2,k,Some(key(child)))}).collect();let t=Instant::now();store.backend.apply(&changes)?;samples.push(t.elapsed().as_nanos()as u64);}
   for parent in [0,count-1]{let rows=store.backend.range(2,&key(parent),fanout as usize)?;ensure!(rows.len()==fanout as usize,"wait count");for(k,v)in rows{ensure!(k[..8]==key(parent)&&k[8..]==v,"wait oracle");verified+=1;}}
  },
  "atomic"=>{let value=payload(start,size(start,string(c,"sizes","32")),version);store.publish(&[(key(start),value)],&[(1,key(start),Some(key(start+1))),(3,key(start),Some(key(start)))])?;verified=1;},
  "check-atomic"=>{let record=store.get(&key(start))?;let edge=store.backend.get(1,&key(start))?;let binding=store.backend.get(3,&key(start))?;
   ensure!(record.is_some()==edge.is_some()&&edge.is_some()==binding.is_some(),"partial publication");if let Some(value)=record.as_ref(){ensure!(*value==payload(start,size(start,string(c,"sizes","32")),version),"wrong value");}result["present"]=json!(record.is_some());verified=1;},
  "relocate"=>result=store.relocate()?,
  "compact"=>store.backend.compact()?,
  "gc"=>result=store.gc()?,
  "submitters"=>result=crate::submitters::run(&mut store,c)?,
  "inspect"=>{},
  _=>bail!("unknown op {mode}")
 }
 let elapsed=wall.elapsed().as_nanos()as u64;let stats=store.stats()?;let close=Instant::now();drop(store);let close_ns=close.elapsed().as_nanos()as u64;
 Ok(json!({"op":mode,"open_ns":open_ns,"wall_ns":elapsed,"close_ns":close_ns,"operations":count,"verified":verified,"latency":quantiles(samples),"stats":stats,"details":result}))
}
