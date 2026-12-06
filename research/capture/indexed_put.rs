pub static REFERENCE_PUT:std::sync::atomic::AtomicBool=std::sync::atomic::AtomicBool::new(false);
pub static ID_CALLS:std::sync::atomic::AtomicU64=std::sync::atomic::AtomicU64::new(0);
fn put_extra(s:&mut Store,records:&[Record],bindings:&[(Vec<u8>,Vec<u8>)],changes:&[Change],q:u64)->Result<()>{
 if REFERENCE_PUT.load(std::sync::atomic::Ordering::Relaxed){return put_extra_reference(s,records,bindings,changes,q);}
 let prepared=records.iter().map(|r|Ok((r.id(),r.encode()?))).collect::<Result<Vec<_>>>()?;
 let mut indices=BTreeMap::<Vec<u8>,usize>::new();
 for(i,(id,bytes))in prepared.iter().enumerate(){if let Some(j)=indices.get(id){ensure!(prepared[*j].1==*bytes,"Corrupt: batch identity collision");}else{indices.insert(id.clone(),i);}}
 let mut rows=Vec::new();let mut extra=changes.to_vec();
 for(i,(r,(id,bytes)))in records.iter().zip(prepared.iter()).enumerate(){
  if indices[id]!=i{continue;}
  if let Some(loc)=s.backend.get(0,id)?{ensure!(s.read_location(&loc)?==*bytes,"Corrupt: immutable record conflict");continue;}
  for child in &r.refs{ensure!(indices.contains_key(child)||s.backend.get(0,child)?.is_some(),"Unavailable: child");}
  for(j,child)in r.refs.iter().enumerate(){let mut key=id.clone();key.extend((j as u64).to_be_bytes());extra.push((1,key,Some(child.clone())));}
  rows.push((id.clone(),bytes.clone()));
 }
 for(k,v)in bindings{if let Some(old)=s.backend.get(3,k)?{ensure!(old==*v,"immutable binding conflict");}extra.push((3,k.clone(),Some(v.clone())));}
 s.cas_publish(&rows,&extra,q)
}
