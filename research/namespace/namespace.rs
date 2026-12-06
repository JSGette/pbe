//! Disposable P01 canonical path index; all traversal stacks are heap allocated.
use super::*;
use sha2::{Digest,Sha256};
const LEAF:usize=128;
const PAYLOAD:usize=32768;
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Entry{pub path:String,pub kind:u8,pub executable:bool,pub blob:Option<Vec<u8>>}
impl Entry{
 fn validate(&self)->Result<()>{path_valid(&self.path)?;ensure!(self.kind<=2&&(!self.executable||self.kind==0),"invalid entry type/flags");ensure!(if self.kind==1{self.blob.is_none()}else{self.blob.as_ref().is_some_and(|b|b.len()==32)},"invalid entry reference");Ok(())}
 fn key(&self)->Vec<u8>{symbols(&self.path)}
 pub fn value(&self)->Value{json!({"path":self.path,"kind":self.kind,"executable":self.executable,"blob":self.blob.as_ref().map(|b|hex(b))})}
}
pub fn path_valid(path:&str)->Result<()>{ensure!(!path.is_empty()&&path.len()<=4096&&path.split('/').count()<=1024,"path bound");for part in path.split('/'){ensure!(super::forest::name_valid(part),"invalid path component");}Ok(())}
fn symbols(path:&str)->Vec<u8>{let mut out=Vec::with_capacity(path.len()*2+1);for b in path.bytes(){let b=b.to_ascii_lowercase();out.extend([1+(b>>4),1+(b&15)]);}out.push(0);out}
#[derive(Clone)]struct Link{id:Vec<u8>,count:u64}
#[derive(Clone)]enum Page{Leaf(Vec<Entry>),Branch(Vec<u8>,Vec<(u8,Link)>)}
fn leaf(entries:&[Entry])->Result<Option<Record>>{
 if entries.len()>LEAF{return Ok(None)}
 let mut refs:Vec<_>=entries.iter().filter_map(|e|e.blob.clone()).collect();refs.sort();refs.dedup();if refs.len()>64{return Ok(None)}
 let mut data=vec![0];data.extend((entries.len()as u16).to_le_bytes());let mut last=None;
 for e in entries{e.validate()?;let key=e.key();if let Some(old)=last{ensure!(old<key,"duplicate/folded alias or unsorted leaf");}last=Some(key);
  data.extend((e.path.len()as u16).to_le_bytes());data.extend(e.path.as_bytes());data.extend([e.kind,e.executable as u8,e.blob.as_ref().map(|b|refs.binary_search(b).unwrap()as u8).unwrap_or(255)]);
 }
 if data.len()>PAYLOAD{return Ok(None)}Ok(Some(record("ns-page",data,refs)))
}
fn branch(prefix:&[u8],children:&[(u8,Link)])->Result<Record>{
 ensure!(prefix.len()<=8192&&prefix.iter().all(|s|(1..=16).contains(s))&&children.len()>=2&&children.len()<=17,"invalid branch shape");
 let mut data=vec![1];data.extend((prefix.len()as u16).to_le_bytes());data.extend(prefix);data.push(children.len()as u8);let mut refs=Vec::new();let mut last=None;
 for (slot,link) in children{ensure!(*slot<=16&&last.is_none_or(|s|s<*slot)&&link.count>0,"invalid branch slot/count");last=Some(*slot);data.push(*slot);data.extend(link.count.to_le_bytes());refs.push(link.id.clone());}Ok(record("ns-page",data,refs))
}
fn take<'a>(data:&mut &'a[u8],n:usize)->Result<&'a[u8]>{ensure!(data.len()>=n,"Corrupt: truncated namespace page");let(a,b)=data.split_at(n);*data=b;Ok(a)}
fn decode(r:&Record)->Result<Page>{
 ensure!(r.kind=="ns-page","Corrupt: page kind");let mut d=r.data.as_slice();let tag=take(&mut d,1)?[0];let n=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;
 let page=match tag{0=>{ensure!(n<=LEAF,"Corrupt: leaf count");let mut entries=Vec::new();for _ in 0..n{let len=u16::from_le_bytes(take(&mut d,2)?.try_into()?)as usize;let path=std::str::from_utf8(take(&mut d,len)?)?.to_owned();let v=take(&mut d,3)?;ensure!(v[1]<=1,"Corrupt: executable");let blob=if v[2]==255{None}else{Some(r.refs.get(v[2]as usize).context("Corrupt: reference index")?.clone())};entries.push(Entry{path,kind:v[0],executable:v[1]==1,blob});}
  let canonical=leaf(&entries)?.context("Corrupt: leaf bounds")?;ensure!(canonical.data==r.data&&canonical.refs==r.refs,"Corrupt: noncanonical leaf");Page::Leaf(entries)},
 1=>{let prefix=take(&mut d,n)?.to_vec();let n=take(&mut d,1)?[0]as usize;ensure!(n==r.refs.len(),"Corrupt: branch arity");let mut children=Vec::new();for id in &r.refs{let slot=take(&mut d,1)?[0];let count=u64::from_le_bytes(take(&mut d,8)?.try_into()?);children.push((slot,Link{id:id.clone(),count}));}branch(&prefix,&children)?;Page::Branch(prefix,children)},_=>bail!("Corrupt: page tag")};ensure!(d.is_empty(),"Corrupt: page trailing bytes");Ok(page)
}
#[derive(Default)]pub struct Stats{reads:u64,staged:u64,encoded:u64,flushes:u64,pending_peak:usize,stack_peak:usize}
impl Stats{pub fn value(&self)->Value{json!({"page_reads":self.reads,"records_staged":self.staged,"encoded_bytes_staged":self.encoded,"flushes":self.flushes,"pending_bytes_peak":self.pending_peak,"stack_peak":self.stack_peak})}}
pub struct Tx<'a>{pub s:&'a mut Store,pub q:u64,pending:BTreeMap<Vec<u8>,Record>,bytes:usize,pub stats:Stats}
impl<'a> Tx<'a>{
 pub fn new(s:&'a mut Store,q:u64)->Self{Self{s,q,pending:BTreeMap::new(),bytes:0,stats:Stats::default()}}
 pub fn flush(&mut self)->Result<()>{if !self.pending.is_empty(){let rows:Vec<_>=self.pending.values().cloned().collect();put(self.s,&rows,&[],self.q)?;self.pending.clear();self.bytes=0;self.stats.flushes+=1;storage::fault("namespace_after_batch");}Ok(())}
 pub fn stage(&mut self,r:Record)->Result<Vec<u8>>{let id=r.id();if self.pending.contains_key(&id){return Ok(id)}let bytes=r.encode()?.len();if self.pending.len()>=128||self.bytes+bytes>1<<20{self.flush()?;}self.stats.staged+=1;self.stats.encoded+=bytes as u64;self.bytes+=bytes;self.stats.pending_peak=self.stats.pending_peak.max(self.bytes);self.pending.insert(id.clone(),r);Ok(id)}
 fn page(&mut self,id:&[u8])->Result<Page>{self.stats.reads+=1;let r=if let Some(r)=self.pending.get(id){r.clone()}else{load(self.s,id,"ns-page")?};decode(&r)}
 pub fn blob(&mut self,data:Vec<u8>)->Result<Vec<u8>>{ensure!(data.len()<=65536,"blob bound");self.stage(record("blob",data,vec![]))}
 pub fn root(&mut self,snapshot:&[u8])->Result<Vec<u8>>{let r=load(self.s,snapshot,"snapshot")?;ensure!(r.data==b"namespace/radix-v1"&&r.refs.len()==1,"invalid namespace snapshot");Ok(r.refs[0].clone())}
 pub fn publish(&mut self,root:Vec<u8>,head:Option<(&str,u64)>)->Result<Value>{
  let r=record("snapshot",b"namespace/radix-v1".to_vec(),vec![root.clone()]);let snapshot=self.stage(r)?;let mut changes=Vec::new();let mut generation=Value::Null;
  if let Some((name,expected))=head{let (key,gkey)=head_keys(name)?;let actual=head_read(self.s,name)?;ensure!(actual.as_ref().map_or(0,|(_,g)|*g)==expected,"stale namespace generation");let next=expected.checked_add(1).context("generation overflow")?;changes.push((3,key,Some(bound(&snapshot))));changes.push((3,gkey,Some(next.to_le_bytes().to_vec())));generation=json!(next);}
  storage::fault("namespace_before_head");let rows:Vec<_>=self.pending.values().cloned().collect();put_extra(self.s,&rows,&[(binding(&snapshot,"//:namespace")?,bound(&snapshot))],&changes,self.q)?;self.pending.clear();self.bytes=0;storage::fault("namespace_after_head");Ok(json!({"snapshot":hex(&snapshot),"root":hex(&root),"generation":generation,"stats":self.stats.value()}))
 }
 pub fn build(&mut self,n:usize,get:&dyn Fn(usize)->Entry)->Result<Vec<u8>>{
  enum Work{Build(usize,usize),Join(Vec<u8>,Vec<(u8,u64)>)}
  let mut work=vec![Work::Build(0,n)];let mut done:Vec<Link>=Vec::new();
  while let Some(w)=work.pop(){self.stats.stack_peak=self.stats.stack_peak.max(work.len()+done.len()+1);match w{
   Work::Build(lo,hi)=>{if hi-lo<=LEAF{let entries:Vec<_>=(lo..hi).map(get).collect();if let Some(r)=leaf(&entries)?{done.push(Link{id:self.stage(r)?,count:(hi-lo)as u64});continue;}}
    ensure!(hi>lo+1,"entry cannot fit page");let a=get(lo).key();let b=get(hi-1).key();let common=a.iter().zip(&b).take_while(|(a,b)|a==b).count();ensure!(common<a.len().min(b.len()),"duplicate key");let prefix=a[..common].to_vec();let mut ranges=Vec::new();let mut start=lo;
    while start<hi{let slot=get(start).key()[common];let(mut l,mut r)=(start+1,hi);while l<r{let m=l+(r-l)/2;if get(m).key()[common]==slot{l=m+1}else{r=m}}ranges.push((slot,start,l));start=l;}
    work.push(Work::Join(prefix,ranges.iter().map(|(slot,l,r)|(*slot,(r-l)as u64)).collect()));for(_,l,r)in ranges.into_iter().rev(){work.push(Work::Build(l,r));}
   },Work::Join(prefix,slots)=>{ensure!(done.len()>=slots.len(),"builder stack");let links=done.split_off(done.len()-slots.len());let children:Vec<_>=slots.iter().zip(links).map(|((slot,count),link)|{assert_eq!(*count,link.count);(*slot,link)}).collect();let count=children.iter().map(|(_,l)|l.count).sum();done.push(Link{id:self.stage(branch(&prefix,&children)?)?,count});}
  }}ensure!(done.len()==1,"builder result");Ok(done.pop().unwrap().id)
 }
 fn collect_small(&mut self,children:&[(u8,Link)])->Result<Vec<Entry>>{let mut stack:Vec<_>=children.iter().rev().map(|(_,l)|l.id.clone()).collect();let mut out=Vec::new();while let Some(id)=stack.pop(){match self.page(&id)?{Page::Leaf(es)=>out.extend(es),Page::Branch(_,cs)=>stack.extend(cs.into_iter().rev().map(|(_,l)|l.id))}ensure!(out.len()<=LEAF,"collapse count mismatch");}Ok(out)}
 fn collapse(&mut self,prefix:Vec<u8>,children:Vec<(u8,Link)>)->Result<Option<Link>>{
  if children.is_empty(){return Ok(None)}if children.len()==1{return Ok(Some(children[0].1.clone()))}let count:u64=children.iter().map(|(_,l)|l.count).sum();
  if count<=LEAF as u64{let es=self.collect_small(&children)?;ensure!(es.len()as u64==count,"Corrupt: subtree count");if let Some(r)=leaf(&es)?{return Ok(Some(Link{id:self.stage(r)?,count}))}}
  Ok(Some(Link{id:self.stage(branch(&prefix,&children)?)?,count}))
 }
 pub fn edit(&mut self,root:&[u8],path:&str,replacement:Option<Entry>)->Result<Vec<u8>>{
  path_valid(path)?;if let Some(e)=&replacement{e.validate()?;ensure!(e.path==path,"replacement path");}let key=symbols(path);let mut id=root.to_vec();let mut stack:Vec<(Vec<u8>,Vec<(u8,Link)>,u8)>=Vec::new();let mut result;
  loop{self.stats.stack_peak=self.stats.stack_peak.max(stack.len()+1);match self.page(&id)?{
   Page::Leaf(mut es)=>{match es.binary_search_by(|e|e.key().cmp(&key)){Ok(i)=>{ensure!(es[i].path==path,"case-fold collision");if let Some(e)=replacement.clone(){es[i]=e}else{es.remove(i);}},Err(i)=>{if let Some(e)=replacement.clone(){es.insert(i,e)}else{bail!("missing delete")}}}result=if es.is_empty(){None}else{Some(Link{id:self.build(es.len(),&|i|es[i].clone())?,count:es.len()as u64})};break;},
   Page::Branch(prefix,children)=>{let common=prefix.iter().zip(&key).take_while(|(a,b)|a==b).count();if common<prefix.len(){let e=replacement.clone().context("missing delete")?;let oldslot=prefix[common];let newslot=key[common];let newid=self.build(1,&|_|e.clone())?;let old=Link{id:id.clone(),count:children.iter().map(|(_,l)|l.count).sum()};let mut cs=vec![(oldslot,old),(newslot,Link{id:newid,count:1})];cs.sort_by_key(|(slot,_)|*slot);result=self.collapse(prefix[..common].to_vec(),cs)?;break;}
    let slot=*key.get(prefix.len()).context("Corrupt: prefix")?;if let Some((_,child))=children.iter().find(|(s,_)|*s==slot){id=child.id.clone();stack.push((prefix,children,slot));}else{let e=replacement.clone().context("missing delete")?;result=Some(Link{id:self.build(1,&|_|e.clone())?,count:1});stack.push((prefix,children,slot));break;}
   }
  }}
  while let Some((prefix,mut children,slot))=stack.pop(){children.retain(|(s,_)|*s!=slot);if let Some(link)=result{children.push((slot,link));children.sort_by_key(|(s,_)|*s);}result=self.collapse(prefix,children)?;}
  if let Some(link)=result{Ok(link.id)}else{self.stage(leaf(&[])?.unwrap())}
 }
 pub fn lookup(&mut self,root:&[u8],path:&str)->Result<Option<Entry>>{path_valid(path)?;let key=symbols(path);let mut id=root.to_vec();loop{match self.page(&id)?{Page::Leaf(es)=>return Ok(es.into_iter().find(|e|e.path==path)),Page::Branch(prefix,cs)=>{if !key.starts_with(&prefix){return Ok(None)}let slot=key[prefix.len()];if let Some((_,c))=cs.into_iter().find(|(s,_)|*s==slot){id=c.id}else{return Ok(None)}}}}}
 pub fn range(&mut self,root:&[u8],start:&str,offset:u64,limit:u64,include:bool)->Result<Value>{
  let target=if start.is_empty(){vec![]}else{path_valid(start)?;symbols(start)};let mut stack=vec![root.to_vec()];let mut skipped=0;let mut count=0;let mut entries=Vec::new();let mut digest=Sha256::new();let mut first=Value::Null;let mut last=Value::Null;
  while let Some(id)=stack.pop(){self.stats.stack_peak=self.stats.stack_peak.max(stack.len()+1);match self.page(&id)?{
   Page::Leaf(es)=>for e in es{if e.key()<target{continue}if skipped<offset{skipped+=1;continue}let bytes=serde_json::to_vec(&e.value())?;digest.update((bytes.len()as u64).to_le_bytes());digest.update(bytes);if count==0{first=e.value()}last=e.value();if include{ensure!(entries.len()<1024,"range response bound");entries.push(e.value());}count+=1;if count==limit{return Ok(json!({"count":count,"skipped":skipped,"first":first,"last":last,"digest":hex(&digest.finalize()),"entries":entries}));}},
   Page::Branch(prefix,cs)=>for(slot,child)in cs.into_iter().rev(){let mut bound=prefix.clone();bound.push(slot);let smaller=bound.iter().zip(&target).find(|(a,b)|a!=b).is_some_and(|(a,b)|a<b);if !smaller{stack.push(child.id)}}
  }}Ok(json!({"count":count,"skipped":skipped,"first":first,"last":last,"digest":hex(&digest.finalize()),"entries":entries}))
 }
}
fn head_keys(name:&str)->Result<(Vec<u8>,Vec<u8>)>{ensure!(!name.is_empty()&&name.len()<=128,"head name");let id=record("namespace-head",name.as_bytes().to_vec(),vec![]).id();let key=binding(&id,"//:namespace-head")?;let mut generation=vec![b'H'];generation.extend(id);Ok((key,generation))}
pub fn head_read(s:&mut Store,name:&str)->Result<Option<(Vec<u8>,u64)>>{let(k,g)=head_keys(name)?;let value=s.backend.get(3,&k)?;let generation=s.backend.get(3,&g)?;match(value,generation){(None,None)=>Ok(None),(Some(v),Some(g))=>{ensure!(v.len()==33&&v[0]==1&&g.len()==8,"Corrupt: namespace head");Ok(Some((v[1..].to_vec(),u64::from_le_bytes(g.try_into().unwrap()))))},_=>bail!("Corrupt: incomplete head")}}
pub fn resolve_blob(s:&mut Store,snapshot:&[u8],path:&str)->Result<Record>{let mut tx=Tx::new(s,0);let root=tx.root(snapshot)?;let e=tx.lookup(&root,path)?.context("Unavailable: namespace path")?;ensure!(e.kind==0,"namespace point source must be file");load(tx.s,&e.blob.unwrap(),"blob")}
