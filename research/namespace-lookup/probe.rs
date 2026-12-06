fn probe_value(page:Page)->Value{match page{Page::Leaf(es)=>json!({"leaf":es.iter().map(|e|e.value()).collect::<Vec<_>>()}),Page::Branch(p,cs)=>json!({"prefix":p,"children":cs.iter().map(|(slot,c)|json!([slot,hex(&c.id),c.count])).collect::<Vec<_>>()})}}
pub fn codec_probe()->Result<Value>{
 let mut checks=0u64;let mut accepted=0u64;let mut rejected=0u64;
 let mut compare=|r:&Record,aux:&BTreeMap<Vec<u8>,Record>|->Result<()>{
  let read=|id:&[u8]|->Result<Record>{aux.get(id).cloned().context("missing reference")};
  let old=old_decode(r,read);let new=decode(r,read);checks+=1;
  match(old,new){(Ok(a),Ok(b))=>{ensure!(probe_value(a)==probe_value(b),"decoded value mismatch at {checks}");accepted+=1;},(Err(_),Err(_))=>{rejected+=1;},(a,b)=>bail!("acceptance mismatch at {}: old={} new={} data={}",checks,a.is_ok(),b.is_ok(),hex(&r.data))};Ok(())
 };
 let mut corpus=Vec::new();
 for count in [0,1,2,63,64,65,127,128,129,1023,2047,2048]{for unique in [false,true]{
  let es=(0..count).map(|i|Entry{path:format!("u{i:05}"),kind:0,executable:i%2==1,blob:Some(record("blob",format!("value-{}",if unique{i}else{i%4}).into_bytes(),vec![]).id())}).collect::<Vec<_>>();
  let leaf=leaf(&es)?.context("probe leaf")?;corpus.push(leaf);
 }}
 for depth in [64,512,1024]{
  let mut es=Vec::new();for i in 1..depth{let path=vec!["d";i].join("/");es.push(Entry{path:path.clone(),kind:1,executable:false,blob:None});es.push(Entry{path:path+"/f",kind:0,executable:false,blob:Some(record("blob",format!("value-{i}").into_bytes(),vec![]).id())});}
  es.sort_by_key(|e|e.key());corpus.push(leaf(&es)?.context("probe deep leaf")?);
 }
 let mut es=vec![Entry{path:"A".into(),kind:1,executable:false,blob:None},Entry{path:"A/link".into(),kind:2,executable:false,blob:Some(vec![7;32])},Entry{path:"B/file".into(),kind:0,executable:true,blob:Some(vec![8;32])}];es.sort_by_key(|e|e.key());corpus.push(leaf(&es)?.context("probe mixed types")?);
 for leaf in &corpus{
  let aux:BTreeMap<_,_>=leaf.aux.iter().map(|r|(r.id(),r.clone())).collect();let r=&leaf.page;compare(r,&aux)?;
  let step=(r.data.len()/128).max(1);
  for i in (0..r.data.len()).step_by(step){
   for bit in [1u8,128]{let mut m=r.clone();m.data[i]^=bit;compare(&m,&aux)?;}
   let mut m=r.clone();m.data.truncate(i);compare(&m,&aux)?;
  }
  let mut m=r.clone();m.data.push(0);compare(&m,&aux)?;
  let mut m=r.clone();m.kind="blob".into();compare(&m,&aux)?;
  for i in 0..r.refs.len(){
   let mut m=r.clone();m.refs.remove(i);compare(&m,&aux)?;
   let mut m=r.clone();m.refs[i]=vec![0;32];compare(&m,&aux)?;
  }
  for(id,chunk)in &aux{for mode in 0..5{
   let mut altered=aux.clone();let mut c=chunk.clone();match mode{0=>{c.refs.reverse();},1=>{c.refs.pop();},2=>c.data.push(0),3=>c.kind="blob".into(),_=>{if !c.refs.is_empty(){c.refs[0]=vec![0;32];}}};altered.insert(id.clone(),c);compare(r,&altered)?;
  }}
 }
 // Direct malformed records exercise aliases, metadata, unused refs and
 // a non-maximal front prefix which still reconstructs a valid path.
 let id=vec![1;32];
 for (paths,kind,flag,extra) in [(vec!["a","a"],0,0,false),(vec!["a","A"],0,0,false),(vec!["b","a"],0,0,false),(vec!["a","ab"],0,0,false),(vec!["a"],3,0,false),(vec!["a"],1,1,false),(vec!["a"],0,0,true),(vec!["CON"],0,0,false),(vec!["a/../b"],0,0,false),(vec!["é","éx"],0,0,false)]{
  let mut data=vec![0];data.extend((paths.len()as u16).to_le_bytes());for path in paths{data.extend(0u16.to_le_bytes());data.extend((path.len()as u16).to_le_bytes());data.extend(path.as_bytes());data.extend([kind,flag,0]);}
  let refs=if extra{vec![id.clone(),vec![2;32]]}else{vec![id.clone()]};compare(&record(PAGE_KIND,data,refs),&BTreeMap::new())?;
 }
 // Branches retain the existing decoder path, including odd-nibble padding.
 for n in [0,1,2,31,8192]{let prefix=vec![1;n];let cs=vec![(0,Link{id:vec![1;32],count:1}),(1,Link{id:vec![2;32],count:2})];let r=branch(&prefix,&cs)?;compare(&r,&BTreeMap::new())?;for i in (0..r.data.len()).step_by((r.data.len()/128).max(1)){let mut m=r.clone();m.data[i]^=128;compare(&m,&BTreeMap::new())?;}}
 Ok(json!({"status":"pass","checks":checks,"accepted":accepted,"rejected":rejected,"valid_leaf_corpus":corpus.len(),"comparison":"acceptance and all decoded values; error text may differ"}))
}
