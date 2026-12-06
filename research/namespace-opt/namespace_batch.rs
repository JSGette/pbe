// Included in the namespace module: preserve the n3 page codec byte-for-byte.
struct EditGroup{key:Vec<u8>,ops:Vec<(String,Option<Entry>)>}
fn apply_group(mut old:Option<Entry>,g:&EditGroup)->Result<Option<Entry>>{
 for(path,new)in &g.ops{if let Some(e)=&old{ensure!(e.path==*path,"case-fold collision");}
  if let Some(e)=new{old=Some(e.clone())}else{ensure!(old.is_some(),"missing delete");old=None;}
 }Ok(old)
}
fn merge_entries(entries:Vec<Entry>,groups:&[EditGroup])->Result<Vec<Entry>>{
 let mut old=entries.into_iter().peekable();let mut out=Vec::new();
 for g in groups{while old.peek().is_some_and(|e|e.key()<g.key){out.push(old.next().unwrap());}
  let present=if old.peek().is_some_and(|e|e.key()==g.key){old.next()}else{None};
  if let Some(e)=apply_group(present,g)?{out.push(e);}
 }out.extend(old);Ok(out)
}
impl<'a> Tx<'a>{
 fn gather(&mut self,first:Page,limit:u64)->Result<Vec<Entry>>{
  let mut current=Some(first);let mut stack=Vec::new();let mut out=Vec::new();
  while let Some(page)=current.take(){match page{Page::Leaf(es)=>out.extend(es),Page::Branch(_,cs)=>stack.extend(cs.into_iter().rev().map(|(_,l)|l.id))}
   ensure!(out.len()as u64<=limit,"Corrupt: gather count");self.stats.stack_peak=self.stats.stack_peak.max(stack.len());
   current=if let Some(id)=stack.pop(){Some(self.page(&id)?)}else{None};
  }ensure!(out.len()as u64==limit,"Corrupt: subtree count");Ok(out)
 }
 pub fn edit_batch(&mut self,root:&[u8],edits:Vec<(String,Option<Entry>)>)->Result<Vec<u8>>{
  ensure!(!edits.is_empty()&&edits.len()<=10000,"edit bound");let mut map=BTreeMap::<Vec<u8>,Vec<(String,Option<Entry>)>>::new();
  for(path,value)in edits{path_valid(&path)?;if let Some(e)=&value{e.validate()?;ensure!(e.path==path,"replacement path");}map.entry(symbols(&path)).or_default().push((path,value));}
  let groups:Vec<_>=map.into_iter().map(|(key,ops)|EditGroup{key,ops}).collect();
  enum Work{Merge(Option<Link>,usize,usize),Join(Vec<u8>,Vec<u8>)}
  let mut work=vec![Work::Merge(Some(Link{id:root.to_vec(),count:0}),0,groups.len())];let mut done:Vec<Option<Link>>=Vec::new();
  while let Some(task)=work.pop(){self.stats.stack_peak=self.stats.stack_peak.max(work.len()+done.len()+1);match task{
   Work::Merge(old,lo,hi)=>{
    if lo==hi{done.push(old);continue;}
    let slice=&groups[lo..hi];let page=if let Some(link)=&old{Some(self.page(&link.id)?)}else{None};
    let (old_count,prefix)=match &page{Some(Page::Leaf(es))=>(es.len()as u64,vec![]),Some(Page::Branch(p,cs))=>(cs.iter().map(|(_,l)|l.count).sum(),p.clone()),None=>(0,vec![])};
    let deletions=slice.iter().filter(|g|g.ops.last().unwrap().1.is_none()).count()as u64;
    let survivors=old_count.saturating_sub(deletions);
    let might_collapse=survivors<=LEAF as u64&&3+survivors*(5+(prefix.len()/2)as u64)<=PAYLOAD as u64;
    if !matches!(page,Some(Page::Branch(..)))||might_collapse{
     ensure!(old_count<=LEAF as u64+deletions,"gather admission bound");
     let es=if let Some(page)=page{self.gather(page,old_count)?}else{vec![]};let es=merge_entries(es,slice)?;
     done.push(if es.is_empty(){None}else{Some(Link{id:self.build(es.len(),&|i|es[i].clone())?,count:es.len()as u64})});continue;
    }
    let Some(Page::Branch(mut prefix,mut children))=page else{unreachable!()};
    let common=prefix.iter().zip(&groups[lo].key).take_while(|(a,b)|a==b).count().min(prefix.iter().zip(&groups[hi-1].key).take_while(|(a,b)|a==b).count());
    if common<prefix.len(){let slot=prefix[common];prefix.truncate(common);children=vec![(slot,Link{id:old.unwrap().id,count:old_count})];}
    let mut ranges=BTreeMap::<u8,(usize,usize)>::new();let mut start=lo;
    while start<hi{let slot=*groups[start].key.get(prefix.len()).context("invalid batch prefix")?;let mut end=start+1;while end<hi&&groups[end].key.get(prefix.len())==Some(&slot){end+=1;}ranges.insert(slot,(start,end));start=end;}
    let mut links:BTreeMap<u8,Link>=children.into_iter().collect();let mut slots:Vec<_>=links.keys().chain(ranges.keys()).copied().collect();slots.sort();slots.dedup();
    work.push(Work::Join(prefix,slots.clone()));for slot in slots.into_iter().rev(){let(l,h)=ranges.get(&slot).copied().unwrap_or((lo,lo));work.push(Work::Merge(links.remove(&slot),l,h));}
   },
   Work::Join(prefix,slots)=>{ensure!(done.len()>=slots.len(),"batch result stack");let links=done.split_off(done.len()-slots.len());let children:Vec<_>=slots.into_iter().zip(links).filter_map(|(slot,link)|link.map(|l|(slot,l))).collect();
    // The survivor lower bound proved that a leaf cannot fit before descending.
    let result=if children.is_empty(){None}else if children.len()==1{Some(children[0].1.clone())}else{let count=children.iter().map(|(_,l)|l.count).sum();Some(Link{id:self.stage(branch(&prefix,&children)?)?,count})};done.push(result);
   }
  }}ensure!(done.len()==1,"batch result");if let Some(link)=done.pop().unwrap(){Ok(link.id)}else{self.stage(leaf(&[])?.unwrap())}
 }
}
