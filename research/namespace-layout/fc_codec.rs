// Included in namespace instead of the original leaf/branch codec.
fn leaf(entries:&[Entry])->Result<Option<Record>>{
 if entries.len()>LEAF{return Ok(None)}
 let mut refs:Vec<_>=entries.iter().filter_map(|e|e.blob.clone()).collect();refs.sort();refs.dedup();if refs.len()>64{return Ok(None)}
 let mut data=vec![0];data.extend((entries.len()as u16).to_le_bytes());let mut last=None;let mut previous="";
 for e in entries{e.validate()?;let key=e.key();if let Some(old)=last{ensure!(old<key,"duplicate/folded alias or unsorted leaf");}last=Some(key);
  let common=previous.bytes().zip(e.path.bytes()).take_while(|(a,b)|a==b).count();let suffix=&e.path.as_bytes()[common..];
  data.extend((common as u16).to_le_bytes());data.extend((suffix.len()as u16).to_le_bytes());data.extend(suffix);data.extend([e.kind,e.executable as u8,e.blob.as_ref().map(|b|refs.binary_search(b).unwrap()as u8).unwrap_or(255)]);previous=&e.path;
 }
 if data.len()>PAYLOAD{return Ok(None)}Ok(Some(record(PAGE_KIND,data,refs)))
}
fn branch(prefix:&[u8],children:&[(u8,Link)])->Result<Record>{
 ensure!(prefix.len()<=8192&&prefix.iter().all(|s|(1..=16).contains(s))&&children.len()>=2&&children.len()<=17,"invalid branch shape");
 let mut data=vec![1];data.extend((prefix.len()as u16).to_le_bytes());for pair in prefix.chunks(2){data.push(((pair[0]-1)<<4)|pair.get(1).map_or(0,|s|s-1));}data.push(children.len()as u8);let mut refs=Vec::new();let mut last=None;
 for(slot,link)in children{ensure!(*slot<=16&&last.is_none_or(|s|s<*slot)&&link.count>0,"invalid branch slot/count");last=Some(*slot);data.push(*slot);data.extend(link.count.to_le_bytes());refs.push(link.id.clone());}Ok(record(PAGE_KIND,data,refs))
}
fn take<'a>(data:&mut &'a[u8],n:usize)->Result<&'a[u8]>{ensure!(data.len()>=n,"Corrupt: truncated namespace page");let(a,b)=data.split_at(n);*data=b;Ok(a)}
fn decode(r:&Record)->Result<Page>{
 ensure!(r.kind==PAGE_KIND,"Corrupt: page kind");let mut d=r.data.as_slice();let tag=take(&mut d,1)?[0];let n=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
 let page=match tag{0=>{ensure!(n<=LEAF,"Corrupt: leaf count");let mut entries=Vec::new();let mut previous=Vec::new();
  for _ in 0..n{let common=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;let length=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;ensure!(common<=previous.len()&&common+length<=4096,"Corrupt: front-code bound");previous.truncate(common);previous.extend(take(&mut d,length)?);let path=std::str::from_utf8(&previous)?.to_owned();let v=take(&mut d,3)?;ensure!(v[1]<=1,"Corrupt: executable");let blob=if v[2]==255{None}else{Some(r.refs.get(v[2]as usize).context("Corrupt: reference index")?.clone())};entries.push(Entry{path,kind:v[0],executable:v[1]==1,blob});}
  let canonical=leaf(&entries)?.context("Corrupt: leaf bounds")?;ensure!(canonical.data==r.data&&canonical.refs==r.refs,"Corrupt: noncanonical leaf");Page::Leaf(entries)},
 1=>{let packed=take(&mut d,(n+1)/2)?;let mut prefix=Vec::new();for b in packed{prefix.extend([1+(b>>4),1+(b&15)]);}prefix.truncate(n);let arity=take(&mut d,1)?[0]as usize;ensure!(arity==r.refs.len(),"Corrupt: branch arity");let mut children=Vec::new();for id in &r.refs{let slot=take(&mut d,1)?[0];let count=u64::from_le_bytes(take(&mut d,8)?.try_into()?);children.push((slot,Link{id:id.clone(),count}));}let canonical=branch(&prefix,&children)?;ensure!(canonical.data==r.data,"Corrupt: noncanonical packed prefix");Page::Branch(prefix,children)},_=>bail!("Corrupt: page tag")};ensure!(d.is_empty(),"Corrupt: page trailing bytes");Ok(page)
}
