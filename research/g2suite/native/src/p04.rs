//! Chunked-demand arm using the unchanged original Store, not the P03 adapter.
use anyhow::{ensure,Result};use serde_json::{json,Value};use sha2::{Digest,Sha256};
use std::{path::Path,time::Instant};use crate::{original_store::Store,storage::payload};
pub fn run(c:&Value)->Result<Value>{let open=Instant::now();let mut store=Store::open(Path::new(c["path"].as_str().unwrap()))?;let open_ns=open.elapsed().as_nanos()as u64;
 let context=c["context"].as_str().unwrap_or("p04-chunks-v1");let action=c["action"].as_str().unwrap_or("read");let begin=Instant::now();
 match action{
  "seed"=>{let count=c["count"].as_u64().unwrap_or(64);ensure!(count>0&&count<=256,"chunk count bound");let mut ids=Vec::new();
   for i in 0..count{let bytes=payload(i,1<<20,0);ids.push(store.transaction(||store.put("blob",&bytes,&[]))?);}
   let manifest=json!({"type":"chunks-v1","chunks":ids,"chunk_bytes":1<<20});
   let root=store.transaction(||{let root=store.json("target",&manifest,&ids)?;store.bind(context,"//:chunks",&root)?;Ok(root)})?;
   Ok(json!({"action":action,"root":root,"chunks":ids,"open_ns":open_ns,"wall_ns":begin.elapsed().as_nanos()as u64,"counts":store.counts()?}))
  },
  "read"=>{let requested=c["indices"].as_array().cloned().unwrap_or_default();let(lease,bytes,lookup)=store.acquire(context,"//:chunks")?;let root=lease.root.clone();
   let result=(||->Result<Value>{let manifest:Value=serde_json::from_slice(&bytes)?;ensure!(manifest["type"]=="chunks-v1","type mismatch");let ids=manifest["chunks"].as_array().unwrap();let mut digest=Sha256::new();let mut loaded=0;let mut per_chunk=Vec::new();
    for index in &requested{let index=index.as_u64().unwrap()as usize;ensure!(index<ids.len(),"chunk index out of bounds");let t=Instant::now();let blob=store.get(ids[index].as_str().unwrap(),"blob")?;per_chunk.push(t.elapsed().as_nanos()as u64);ensure!(blob==payload(index as u64,1<<20,0),"independent generated-byte check");loaded+=blob.len();digest.update(&blob);}
    let digest:String=digest.finalize().iter().map(|b|format!("{b:02x}")).collect();
    Ok(json!({"root":root,"lookup":lookup,"requested_chunks":requested,"loaded_payload_bytes":loaded,"manifest_bytes":bytes.len(),"record_reads":store.reads.get(),"digest":digest,"chunk_ns":per_chunk}))})();
   let release_ns=store.release(lease)?;let mut value=result?;value["open_ns"]=json!(open_ns);value["wall_ns"]=json!(begin.elapsed().as_nanos()as u64);value["release_ns"]=json!(release_ns);Ok(value)
  },
  "gc"=>store.gc(),"counts"=>store.counts(),
  "revoke"=>Ok(json!({"removed":store.unbind(context,"//:chunks",true)?})),
  _=>anyhow::bail!("unknown P04 action")
 }
}
