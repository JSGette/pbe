// Included in namespace: direct leaves or bounded deterministic reference pages.
const REF_KIND:&str="ns-refs64-v1";
struct LeafRecords{page:Record,aux:Vec<Record>}
fn leaf(entries:&[Entry])->Result<Option<LeafRecords>>{
 if entries.len()>LEAF{return Ok(None)}
 let mut blobs:Vec<_>=entries.iter().filter_map(|e|e.blob.clone()).collect();blobs.sort();blobs.dedup();let indirect=blobs.len()>64;
 let aux:Vec<_>=if indirect{blobs.chunks(64).map(|refs|record(REF_KIND,vec![],refs.to_vec())).collect()}else{vec![]};
 let refs=if indirect{aux.iter().map(|r|r.id()).collect()}else{blobs.clone()};
 let mut data=vec![if indirect{2}else{0}];data.extend((entries.len()as u16).to_le_bytes());if indirect{data.extend((blobs.len()as u16).to_le_bytes());}
 let mut last=None;let mut previous="";
 for e in entries{e.validate()?;let key=e.key();if let Some(old)=last{ensure!(old<key,"duplicate/folded alias or unsorted leaf");}last=Some(key);
  let common=previous.bytes().zip(e.path.bytes()).take_while(|(a,b)|a==b).count();let suffix=&e.path.as_bytes()[common..];
  data.extend((common as u16).to_le_bytes());data.extend((suffix.len()as u16).to_le_bytes());data.extend(suffix);data.extend([e.kind,e.executable as u8]);
  let index=e.blob.as_ref().map(|b|blobs.binary_search(b).unwrap()as u16).unwrap_or(u16::MAX);
  if indirect{data.extend(index.to_le_bytes());}else{data.push(if index==u16::MAX{255}else{index as u8});}previous=&e.path;
 }
 if data.len()>PAYLOAD{return Ok(None)}Ok(Some(LeafRecords{page:record(PAGE_KIND,data,refs),aux}))
}
fn branch(prefix:&[u8],children:&[(u8,Link)])->Result<Record>{
 ensure!(prefix.len()<=8192&&prefix.iter().all(|s|(1..=16).contains(s))&&children.len()>=2&&children.len()<=17,"invalid branch shape");
 let mut data=vec![1];data.extend((prefix.len()as u16).to_le_bytes());for pair in prefix.chunks(2){data.push(((pair[0]-1)<<4)|pair.get(1).map_or(0,|s|s-1));}data.push(children.len()as u8);let mut refs=Vec::new();let mut last=None;
 for(slot,link)in children{ensure!(*slot<=16&&last.is_none_or(|s|s<*slot)&&link.count>0,"invalid branch slot/count");last=Some(*slot);data.push(*slot);data.extend(link.count.to_le_bytes());refs.push(link.id.clone());}Ok(record(PAGE_KIND,data,refs))
}
fn take<'a>(data:&mut &'a[u8],n:usize)->Result<&'a[u8]>{ensure!(data.len()>=n,"Corrupt: truncated namespace page");let(a,b)=data.split_at(n);*data=b;Ok(a)}
fn decode(r:&Record,mut read_ref:impl FnMut(&[u8])->Result<Record>)->Result<Page>{
 ensure!(r.kind==PAGE_KIND&&r.data.len()<=PAYLOAD&&r.refs.len()<=64,"Corrupt: page kind/bounds");let mut d=r.data.as_slice();let tag=take(&mut d,1)?[0];let n=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
 let page=match tag{0|2=>{
  ensure!(n<=LEAF,"Corrupt: leaf count");let indirect=tag==2;
  let blobs=if indirect{
   let count=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;ensure!(count>64&&count<=n&&r.refs.len()==(count+63)/64,"Corrupt: reference count");let mut ids=Vec::with_capacity(count);
   for(i,id)in r.refs.iter().enumerate(){let chunk=read_ref(id)?;let expected=(count-i*64).min(64);ensure!(chunk.kind==REF_KIND&&chunk.data.is_empty()&&chunk.refs.len()==expected,"Corrupt: reference chunk shape");ids.extend(chunk.refs);}
   ensure!(ids.windows(2).all(|p|p[0]<p[1]),"Corrupt: reference order");ids
  }else{r.refs.clone()};
  let mut entries=Vec::new();let mut previous=Vec::new();
  for _ in 0..n{let common=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;let length=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;ensure!(common<=previous.len()&&common+length<=4096,"Corrupt: front-code bound");previous.truncate(common);previous.extend(take(&mut d,length)?);let path=std::str::from_utf8(&previous)?.to_owned();let v=take(&mut d,2)?;ensure!(v[1]<=1,"Corrupt: executable");
   let index=if indirect{u16::from_le_bytes(take(&mut d,2)?.try_into()?)}else{let b=take(&mut d,1)?[0];if b==255{u16::MAX}else{b as u16}};
   let blob=if index==u16::MAX{None}else{Some(blobs.get(index as usize).context("Corrupt: reference index")?.clone())};entries.push(Entry{path,kind:v[0],executable:v[1]==1,blob});
  }
  let canonical=leaf(&entries)?.context("Corrupt: leaf bounds")?;ensure!(canonical.page.data==r.data&&canonical.page.refs==r.refs,"Corrupt: noncanonical leaf");Page::Leaf(entries)
 },1=>{let packed=take(&mut d,(n+1)/2)?;let mut prefix=Vec::new();for b in packed{prefix.extend([1+(b>>4),1+(b&15)]);}prefix.truncate(n);let arity=take(&mut d,1)?[0]as usize;ensure!(arity==r.refs.len(),"Corrupt: branch arity");let mut children=Vec::new();for id in &r.refs{let slot=take(&mut d,1)?[0];let count=u64::from_le_bytes(take(&mut d,8)?.try_into()?);children.push((slot,Link{id:id.clone(),count}));}let canonical=branch(&prefix,&children)?;ensure!(canonical.data==r.data,"Corrupt: noncanonical packed prefix");Page::Branch(prefix,children)},_=>bail!("Corrupt: page tag")};ensure!(d.is_empty(),"Corrupt: page trailing bytes");Ok(page)
}
