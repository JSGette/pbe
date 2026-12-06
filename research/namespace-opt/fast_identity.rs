// Exact original identity stream, avoiding per-reference heap hex formatting.
fn fast_record_id(r:&Record)->Vec<u8>{
 use sha2::{Digest,Sha256};
 let mut h=Sha256::new();h.update(b"PBE/native-slice/record/v1\0");h.update((r.kind.len()as u64).to_le_bytes());h.update(r.kind.as_bytes());h.update((r.data.len()as u64).to_le_bytes());h.update(&r.data);h.update((r.refs.len()as u64).to_le_bytes());
 const HEX:&[u8;16]=b"0123456789abcdef";let mut encoded=[0u8;64];
 for reference in &r.refs{assert_eq!(reference.len(),32);for(i,b)in reference.iter().enumerate(){encoded[2*i]=HEX[(b>>4)as usize];encoded[2*i+1]=HEX[(b&15)as usize];}h.update(encoded);}
 h.finalize().to_vec()
}
fn record_identity_proof()->Result<Value>{
 let mut kinds=vec!["blob".to_owned(),"ns-page".into(),"snapshot".into(),"runtime".into(),"action".into(),"action-result".into(),"exec-context".into(),"exec-target".into(),"context".into(),"plan".into(),"target".into(),"directory".into()];kinds.push("x".repeat(64));let mut cases=Vec::new();
 for kind in kinds{for size in [0usize,1,31,32,63,64,4096,32768,65536]{for count in [0usize,1,2,17,64]{let data=(0..size).map(|i|((i*17+kind.len())%256)as u8).collect();let refs:Vec<Vec<u8>>=(0..count).map(|j|(0..32).map(|i|((j*31+i*7)%256)as u8).collect()).collect();let r=record(&kind,data,refs);let old=crate::original_store::identity(&r.kind,&r.data,&r.refs.iter().map(|r|hex(r)).collect::<Vec<_>>());let id=r.id();ensure!(hex(&id)==old&&Record::decode(&r.encode()?)?.id()==id,"identity mismatch");cases.push(json!({"kind":kind,"bytes":size,"refs":count,"id":hex(&id)}));}}}
 Ok(json!({"cases":cases}))
}
