// Same format and acceptance conditions as decode -> leaf -> byte comparison.
// Validate the unique canonical representation during the decoding pass.
fn decode(r:&Record,mut read_ref:impl FnMut(&[u8])->Result<Record>)->Result<Page>{
 ensure!(r.kind==PAGE_KIND&&r.data.len()<=PAYLOAD&&r.refs.len()<=64,"Corrupt: page kind/bounds");
 let mut d=r.data.as_slice();let tag=take(&mut d,1)?[0];let n=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
 let page=match tag{0|2=>{
  ensure!(n<=LEAF,"Corrupt: leaf count");let indirect=tag==2;
  let blobs=if indirect{
   let count=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
   ensure!(count>64&&count<=n&&r.refs.len()==(count+63)/64,"Corrupt: reference count");let mut ids=Vec::with_capacity(count);
   for(i,id)in r.refs.iter().enumerate(){
    let chunk=read_ref(id)?;let expected=(count-i*64).min(64);
    ensure!(chunk.kind==REF_KIND&&chunk.data.is_empty()&&chunk.refs.len()==expected,"Corrupt: reference chunk shape");
    // The old canonical encoder recomputed these IDs. Preserve that check,
    // including for an in-memory reader, independently of Store::load.
    ensure!(chunk.id()==*id,"Corrupt: noncanonical reference chunk");ids.extend(chunk.refs);
   }ids
  }else{r.refs.clone()};
  ensure!(blobs.windows(2).all(|p|p[0]<p[1]),"Corrupt: reference order");
  let mut used=vec![false;blobs.len()];let mut entries:Vec<Entry>=Vec::with_capacity(n);let mut previous=Vec::new();let mut paths=PathPrefixValidator::default();
  for _ in 0..n{
   let common=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;let length=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
   ensure!(common<=previous.len()&&common+length<=4096,"Corrupt: front-code bound");let suffix=take(&mut d,length)?;
   // Prefix bytes are inherited; a differing next byte (or exhausted path)
   // proves that this is the exact maximal common prefix, without rescanning.
   ensure!(length==0||common==previous.len()||suffix[0]!=previous[common],"Corrupt: noncanonical front prefix");
   previous.truncate(common);previous.extend(suffix);let path=std::str::from_utf8(&previous)?.to_owned();
   paths.validate(&path,common)?;
   if let Some(old)=entries.last(){ensure!(old.path.bytes().map(|b|b.to_ascii_lowercase()).cmp(path.bytes().map(|b|b.to_ascii_lowercase())).is_lt(),"duplicate/folded alias or unsorted leaf");}
   let v=take(&mut d,2)?;ensure!(v[1]<=1,"Corrupt: executable");
   let index=if indirect{u16::from_le_bytes(take(&mut d,2)?.try_into()?)}else{let b=take(&mut d,1)?[0];if b==255{u16::MAX}else{b as u16}};
   let blob=if index==u16::MAX{None}else{let b=blobs.get(index as usize).context("Corrupt: reference index")?;used[index as usize]=true;Some(b.clone())};
   let entry=Entry{path,kind:v[0],executable:v[1]==1,blob};entry.validate_metadata()?;entries.push(entry);
  }
  // Sorted, unique and fully used references are exactly the encoder's
  // sorted/deduplicated table; indices therefore have one canonical value.
  ensure!(used.iter().all(|v|*v),"Corrupt: unused reference");Page::Leaf(entries)
 },1=>{
  let packed=take(&mut d,(n+1)/2)?;let mut prefix=Vec::new();for b in packed{prefix.extend([1+(b>>4),1+(b&15)]);}prefix.truncate(n);
  let arity=take(&mut d,1)?[0]as usize;ensure!(arity==r.refs.len(),"Corrupt: branch arity");let mut children=Vec::new();
  for id in &r.refs{let slot=take(&mut d,1)?[0];let count=u64::from_le_bytes(take(&mut d,8)?.try_into()?);children.push((slot,Link{id:id.clone(),count}));}
  let canonical=branch(&prefix,&children)?;ensure!(canonical.data==r.data,"Corrupt: noncanonical packed prefix");Page::Branch(prefix,children)
 },_=>bail!("Corrupt: page tag")};ensure!(d.is_empty(),"Corrupt: page trailing bytes");Ok(page)
}
