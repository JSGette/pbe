#[derive(Deserialize)]#[serde(tag="op",rename_all="lowercase",deny_unknown_fields)]
enum Edit{
 Put{path:String,data_hex:String,executable:bool},
 Remove{path:String}, Mode{path:String,executable:bool},
 Mkdir{path:String}, Rename{path:String,to:String},
}
#[derive(Default,Serialize)]struct EditStats{visited_directories:usize,staged_records:usize,staged_encoded_bytes:usize,changed_bytes:usize}
struct Editor{pending:BTreeMap<Vec<u8>,Record>,stats:EditStats}
impl Editor{
 fn stage(&mut self,r:Record)->Result<Vec<u8>>{
  let id=r.id();if let Some(old)=self.pending.get(&id){ensure!(old.encode()?==r.encode()?,"Corrupt: staged identity collision");return Ok(id);}
  ensure!(self.pending.len()<512&&self.stats.staged_encoded_bytes+size(&r)<=1<<20,"edit staging bound");
  self.stats.staged_encoded_bytes+=size(&r);self.pending.insert(id.clone(),r);self.stats.staged_records=self.pending.len();Ok(id)
 }
 fn directory(&mut self,s:&mut Store,id:&[u8])->Result<Vec<Entry>>{
  self.stats.visited_directories+=1;match self.pending.get(id){Some(r)=>decode_entries(r),None=>entries(s,id)}
 }
 fn lookup(&mut self,s:&mut Store,tree:&[u8],path:&str)->Result<Entry>{
  let parts=components(path)?;ensure!(!parts.is_empty(),"edit root forbidden");let mut id=tree.to_vec();
  for(i,part)in parts.iter().enumerate(){let e=self.directory(s,&id)?.into_iter().find(|e|e.name==*part).context("edit source missing")?;
   if i+1==parts.len(){return Ok(e);}ensure!(e.kind=="directory","edit through file");id=unhex(&e.id)?;
  }bail!("empty edit")
 }
 fn change(&mut self,s:&mut Store,tree:&[u8],parts:&[&str],value:Option<Entry>,must_absent:bool)->Result<Vec<u8>>{
  ensure!(!parts.is_empty(),"edit root forbidden");let mut entries=self.directory(s,tree)?;let pos=entries.iter().position(|e|e.name==parts[0]);
  if parts.len()>1{
   let i=pos.context("edit parent missing")?;ensure!(entries[i].kind=="directory","edit through file");let id=unhex(&entries[i].id)?;
   entries[i].id=hex(&self.change(s,&id,&parts[1..],value,must_absent)?);
  }else if let Some(mut value)=value{
   value.name=parts[0].into();if let Some(i)=pos{ensure!(!must_absent&&entries[i].kind=="file"&&value.kind=="file","edit replacement type/conflict");entries[i]=value;}
   else{ensure!(entries.len()<64,"directory child limit");entries.push(value);}
  }else{entries.remove(pos.context("remove missing path")?);}
  entries.sort_by(|a,b|a.name.cmp(&b.name));let refs=entries.iter().map(|e|unhex(&e.id)).collect::<Result<Vec<_>>>()?;
  let r=record("directory",canonical(&entries)?,refs);decode_entries(&r)?;self.stage(r)
 }
}
fn head_keys(c:&Value)->Result<(Vec<u8>,Vec<u8>)>{
 let name=c["head"].as_str().context("head name")?;ensure!(name.len()<=32&&name_valid(name),"head name");
 let id=record("source-head-name",name.as_bytes().to_vec(),vec![]).id();let mut generation=vec![b'H'];generation.extend(&id);Ok((binding(&id,"//:source-head")?,generation))
}
fn read_head(s:&mut Store,key:&[u8],generation:&[u8])->Result<Option<(Vec<u8>,u64)>>{
 match(s.backend.get(3,key)?,s.backend.get(3,generation)?){
  (None,None)=>Ok(None),
  (Some(root),Some(g))=>{ensure!(root.len()==33&&root[0]==1&&g.len()==8,"Corrupt: source head");Ok(Some((root[1..].to_vec(),u64::from_le_bytes(g.try_into().unwrap()))))},
  _=>bail!("Corrupt: incomplete source head")
 }
}
fn v2_tree(s:&mut Store,snapshot:&[u8])->Result<Vec<u8>>{let r=load(s,snapshot,"snapshot")?;ensure!(r.data==V2&&r.refs.len()==1,"source edit requires v2 snapshot");let tree=r.refs[0].clone();entries(s,&tree)?;Ok(tree)}
pub fn head(s:&mut Store,q:u64,c:&Value)->Result<Value>{
 let(key,g)=head_keys(c)?;let current=read_head(s,&key,&g)?;
 if let Some(snapshot)=c["snapshot"].as_str(){
  ensure!(current.is_none(),"source head already exists");let snapshot=unhex(snapshot)?;v2_tree(s,&snapshot)?;
  s.cas_publish(&[],&[(3,key,Some(bound(&snapshot))),(3,g,Some(1u64.to_le_bytes().to_vec()))],q)?;
  Ok(json!({"snapshot":hex(&snapshot),"generation":1}))
 }else{let(snapshot,generation)=current.context("source head missing")?;Ok(json!({"snapshot":hex(&snapshot),"generation":generation}))}
}
pub fn edit(s:&mut Store,q:u64,c:&Value)->Result<Value>{
 let(key,g)=head_keys(c)?;let(base,generation)=read_head(s,&key,&g)?.context("source head missing")?;
 ensure!(c["base"].as_str()==Some(hex(&base).as_str())&&c["generation"].as_u64()==Some(generation),"Conflict: stale source head");
 let next_generation=generation.checked_add(1).context("source generation overflow")?;
 let edits:Vec<Edit>=serde_json::from_value(c["edits"].clone())?;ensure!(!edits.is_empty()&&edits.len()<=16,"edit operation bound");
 let mut tree=v2_tree(s,&base)?;let mut editor=Editor{pending:BTreeMap::new(),stats:EditStats::default()};
 for op in edits{
  match op{
   Edit::Put{path,data_hex,executable}=>{
    ensure!(data_hex.len()<=131072&&data_hex.len()%2==0&&data_hex.bytes().all(|b|b.is_ascii_hexdigit()),"edit blob encoding/bound");
    let bytes=(0..data_hex.len()).step_by(2).map(|i|u8::from_str_radix(&data_hex[i..i+2],16).map_err(Into::into)).collect::<Result<Vec<u8>>>()?;
    editor.stats.changed_bytes+=bytes.len();ensure!(editor.stats.changed_bytes<=65536,"edit changed-byte bound");
    let id=editor.stage(record("blob",bytes,vec![]))?;tree=editor.change(s,&tree,&components(&path)?,Some(Entry{name:String::new(),kind:"file".into(),id:hex(&id),executable}),false)?;
   },
   Edit::Remove{path}=>tree=editor.change(s,&tree,&components(&path)?,None,false)?,
   Edit::Mode{path,executable}=>{let mut e=editor.lookup(s,&tree,&path)?;ensure!(e.kind=="file","mode requires file");e.executable=executable;tree=editor.change(s,&tree,&components(&path)?,Some(e),false)?;},
   Edit::Mkdir{path}=>{let id=editor.stage(record("directory",canonical(&Vec::<Entry>::new())?,vec![]))?;tree=editor.change(s,&tree,&components(&path)?,Some(Entry{name:String::new(),kind:"directory".into(),id:hex(&id),executable:false}),true)?;},
   Edit::Rename{path,to}=>{let e=editor.lookup(s,&tree,&path)?;ensure!(e.kind=="file","rename supports files only in this finite profile");tree=editor.change(s,&tree,&components(&path)?,None,false)?;tree=editor.change(s,&tree,&components(&to)?,Some(e),true)?;},
  }
 }
 let snapshot=record("snapshot",V2.to_vec(),vec![tree.clone()]);let id=editor.stage(snapshot)?;
 if c["pause"].as_str()==Some("before_head_commit"){pause(json!({"ready":true,"point":"before_head_commit","snapshot":hex(&id)}))?;}
 storage::fault("source_before_head_commit");let t=Instant::now();
 put_extra(s,&editor.pending.into_values().collect::<Vec<_>>(),&[(binding(&id,"//:snapshot")?,bound(&id))],&[(3,key,Some(bound(&id))),(3,g,Some(next_generation.to_le_bytes().to_vec()))],q)?;
 let publish_ns=t.elapsed().as_nanos()as u64;storage::fault("source_after_head_commit");
 Ok(json!({"snapshot":hex(&id),"tree":hex(&tree),"generation":next_generation,"base":hex(&base),"stats":editor.stats,"publish_ns":publish_ns,"workspace_reads":0,"publish_calls":1}))
}
