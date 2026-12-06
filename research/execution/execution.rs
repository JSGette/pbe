// Included in c3 composition so canonical record/publication ownership is reused.
mod forest{include!("forest.rs");}
mod processes{include!("processes.rs");}
mod plan{
 use anyhow::{Context,Result,ensure};use serde::{Serialize,Deserialize};
 use std::{collections::{BTreeMap,BTreeSet},path::{Path,Component}};
 include!("action_plan.rs");
}
pub fn leaf_main(){if let Err(e)=processes::leaf(){eprintln!("{e:#}");std::process::exit(2);}}
fn runtime()->Result<Record>{
 use sha2::{Digest,Sha256};use std::io::Read;
 let mut f=File::open(std::env::current_exe()?)?;ensure!(f.metadata()?.len()<=64<<20,"runtime bound");let mut h=Sha256::new();let mut buf=[0u8;65536];loop{let n=f.read(&mut buf)?;if n==0{break;}h.update(&buf[..n]);}
 Ok(record("runtime",serde_json::to_vec(&json!({"protocol":"builtin/pbe-action-tool/v1","sha256":hex(&h.finalize())}))?,vec![]))
}
fn execution_exact(s:&mut Store,ctx:&[u8])->Result<Option<Value>>{
 let observed=Arc::new(Mutex::new(BTreeMap::<String,u64>::new()));let stats=observed.clone();let Backend::Sql(db)=&mut s.backend else{bail!("SQLite required")};db.flush_prepared_statement_cache();
 db.authorizer(Some(move|c:AuthContext<'_>|{let denied=match c.action{
  AuthAction::Read{table_name,..}=>{*stats.lock().unwrap().entry(table_name.into()).or_default()+=1;!matches!(table_name,"cas_records"|"cas_bindings")},
  AuthAction::Insert{..}|AuthAction::Update{..}|AuthAction::Delete{..}=>true,_=>false};if denied{Authorization::Deny}else{Authorization::Allow}}))?;
 let start=Instant::now();let result=(||->Result<Option<Value>>{let Some(v)=s.backend.get(3,&binding(ctx,"//:build")?)?else{return Ok(None)};ensure!(v.len()==33&&v[0]==1,"revoked/corrupt target binding");let root=load(s,&v[1..],"exec-target")?;ensure!(root.refs.first().is_some_and(|r|r==ctx),"target context mismatch");let data:Value=serde_json::from_slice(&root.data)?;
  let roots=data["roots"].as_object().context("target roots")?;ensure!(roots.len()<=16&&root.refs.len()==roots.len()+1,"target shape");let ids:Vec<Vec<u8>>=roots.values().map(|v|unhex(v.as_str().unwrap_or(""))).collect::<Result<_>>()?;ensure!(ids==root.refs[1..],"target refs mismatch");
  Ok(Some(json!({"hit":true,"target":hex(&root.id()),"roots":roots,"lookup_ns":start.elapsed().as_nanos()as u64,"executed":0,"scheduler_entered":false})))})();
 let Backend::Sql(db)=&mut s.backend else{unreachable!()};db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;let mut value=result?;if let Some(v)=&mut value{v["sql_access"]=json!(*observed.lock().unwrap());}Ok(value)
}
fn action_hit(s:&mut Store,key:&[u8])->Result<Option<Vec<u8>>>{
 let Some(v)=s.backend.get(3,&binding(key,"//:action")?)?else{return Ok(None)};ensure!(v.len()==33&&v[0]==1,"corrupt action binding");let r=load(s,&v[1..],"action-result")?;ensure!(r.data==key&&r.refs.len()==2&&r.refs[0]==key,"corrupt action result");load(s,key,"action")?;let blob=load(s,&r.refs[1],"blob")?;ensure!(blob.data.len()==65,"action output size");Ok(Some(blob.id()))
}
fn attempt(s:&mut Store,key:Vec<u8>,node:&str,generation:u64,state:&str)->Result<()>{s.quota_checkpoint()?;s.backend.apply(&[(2,key,Some(serde_json::to_vec(&json!({"node":node,"generation":generation,"state":state}))?))])?;Ok(())}
fn exec_build(s:&mut Store,ctx:&[u8],q:u64,c:&Value)->Result<Value>{
 if let Some(v)=execution_exact(s,ctx)?{return Ok(v);}
 ensure!(!s.quota_pending()?,"Backpressure: relocation pending");let context=load(s,ctx,"exec-context")?;ensure!(context.refs.len()==2,"context refs");let plan:plan::Plan=serde_json::from_slice(&context.data)?;let needed=plan.validate()?;
 let runtime=runtime()?;ensure!(runtime.id()==context.refs[1],"sealed runtime differs from current executable");load(s,&context.refs[1],"runtime")?;
 let generation=s.backend.get(3,b"execution-generation")?.map(|v|u64::from_le_bytes(v.try_into().unwrap())).unwrap_or(0).checked_add(1).context("generation overflow")?;
 s.quota_checkpoint()?;let Backend::Sql(db)=&s.backend else{unreachable!()};db.execute("DELETE FROM cas_waits",[])?;s.quota_checkpoint()?;s.backend.apply(&[(3,b"execution-generation".to_vec(),Some(generation.to_le_bytes().to_vec()))])?;
 let jobs=n(c,"jobs",4)as usize;let mut requests=n(c,"requests",1);ensure!((1..=8).contains(&jobs)&&(1..=64).contains(&requests),"jobs/requests bound");let timeout=n(c,"timeout_ms",5000);ensure!(timeout>0&&timeout<=30000,"timeout bound");
 let containment=crate::lifetime::Containment::new()?;let started=Instant::now();let mut events=Vec::new();let mut active=Vec::<processes::Active>::new();let mut done=BTreeMap::<String,Vec<u8>>::new();let(mut executed,mut hits,mut peak,mut serial)=(0,0,0,0u64);let mut cancel_applied=false;
 macro_rules! event{($kind:expr,$extra:expr)=>{{let mut v=$extra;v["event"]=json!($kind);v["ns"]=json!(started.elapsed().as_nanos()as u64);events.push(v);}}}
 while done.len()<needed.len(){
  let mut progressed=false;let mut i=0;
  while i<active.len(){
   if let Some(status)=active[i].child.try_wait()?{
    let mut task=active.remove(i);task.reaped=true;progressed=true;event!("reaped",json!({"node":task.node,"pid":task.child.id(),"success":status.success()}));
    if !status.success(){attempt(s,task.attempt.clone(),&task.node,generation,"failed")?;bail!("action {} failed",task.node);}
    let bytes=task.receipt()?;storage::fault("execution_after_output");let blob=record("blob",bytes,vec![]);let result=record("action-result",task.key.clone(),vec![task.key.clone(),blob.id()]);
    storage::fault("execution_before_action_commit");
    // Record, edges, AC binding and completion receipt use one pack/index commit.
    let mut records=Vec::new();for r in [blob.clone(),result.clone()]{if let Some(loc)=s.backend.get(0,&r.id())?{ensure!(s.read_location(&loc)?==r.encode()?,"immutable output conflict");}else{records.push(r);}}
    let mut extra=Vec::new();for r in &records{for(ord,child)in r.refs.iter().enumerate(){let mut k=r.id();k.extend((ord as u64).to_be_bytes());extra.push((1,k,Some(child.clone())));}}
    let bk=binding(&task.key,"//:action")?;ensure!(s.backend.get(3,&bk)?.is_none(),"action binding conflict");extra.push((3,bk,Some(bound(&result.id()))));extra.push((2,task.attempt.clone(),Some(serde_json::to_vec(&json!({"node":task.node,"generation":generation,"state":"complete"}))?)));
    s.cas_publish(&records.iter().map(|r|Ok((r.id(),r.encode()?))).collect::<Result<Vec<_>>>()?,&extra,q)?;storage::fault("execution_after_action_commit");
    event!("committed",json!({"node":task.node,"key":hex(&task.key),"artifact":hex(&blob.id())}));done.insert(task.node.clone(),blob.id());
   }else{ensure!(active[i].start.elapsed().as_millis()<timeout as u128,"action timeout");i+=1;}
  }
  for node in &plan.nodes{
   if active.len()>=jobs{break;}if !needed.contains(&node.id)||done.contains_key(&node.id)||active.iter().any(|a|a.node==node.id)||!node.deps.iter().all(|d|done.contains_key(d)){continue;}
   let mut refs=vec![runtime.id()];let mut inputs=Vec::new();
   for name in &node.sources{let r=forest::resolve(s,&context.refs[0],name)?;ensure!(r.kind=="blob","action source must be file");refs.push(r.id());inputs.push(r.data);}
   for name in &node.deps{let r=load(s,&done[name],"blob")?;refs.push(r.id());inputs.push(r.data);}
   ensure!(inputs.iter().map(Vec::len).sum::<usize>()<=1<<20,"action total input bound");let spec=record("action",serde_json::to_vec(&json!({"protocol":"pbe-action-tool/v1","flavor":node.flavor}))?,refs);let key=spec.id();
   if let Some(output)=action_hit(s,&key)?{done.insert(node.id.clone(),output);hits+=1;progressed=true;event!("cached",json!({"node":node.id,"key":hex(&key)}));continue;}
   if active.iter().any(|a|a.key==key){continue;}put(s,&[spec],&[],q)?;serial+=1;let mut ak=vec![b'T'];ak.extend(generation.to_be_bytes());ak.extend(serial.to_be_bytes());attempt(s,ak.clone(),&node.id,generation,"running")?;
   let input=processes::Input{flavor:node.flavor.clone(),inputs,delay_ms:n(c,"delay_ms",0)};
   let task=processes::spawn(node.id.clone(),key.clone(),ak,input,&containment)?;event!("spawned",json!({"node":node.id,"key":hex(&key),"pid":task.child.id(),"deps":node.deps}));active.push(task);executed+=1;peak=peak.max(active.len());progressed=true;
   if c["pause"].as_str()==Some("after_spawn")&&executed==1{emit(&json!({"ready":true,"point":"after_spawn","child":active[0].child.id(),"generation":generation}))?;let mut line=String::new();io::stdin().read_line(&mut line)?;ensure!(line.trim()=="continue","build probe cancelled");}
   if !cancel_applied&&c["cancel_after_spawn"].as_u64().is_some_and(|n|executed>=n){cancel_applied=true;requests=if c["cancel_all"].as_bool().unwrap_or(false){0}else{requests-1};event!("cancelled",json!({"remaining_requests":requests}));}
   if requests==0{break;}
  }
  if requests==0{for task in &active{attempt(s,task.attempt.clone(),&task.node,generation,"cancelled")?;}active.clear();containment.finish()?;return Ok(json!({"hit":false,"published":false,"cancelled":true,"executed":executed,"cache_hits":hits,"max_active":peak,"events":events,"remaining_requests":0}));}
  ensure!(progressed||!active.is_empty(),"action scheduler stalled");if !progressed{std::thread::sleep(std::time::Duration::from_millis(1));}
 }
 ensure!(active.is_empty(),"unreaped action");containment.finish()?;
 let roots:BTreeMap<String,String>=plan.roots.iter().map(|name|(name.clone(),hex(&done[name]))).collect();let mut refs=vec![ctx.to_vec()];for id in roots.values(){refs.push(unhex(id)?);}let target=record("exec-target",serde_json::to_vec(&json!({"roots":roots}))?,refs);
 storage::fault("execution_before_target_commit");put(s,&[target.clone()],&[(binding(ctx,"//:build")?,bound(&target.id()))],q)?;
 Ok(json!({"hit":false,"published":true,"target":hex(&target.id()),"roots":roots,"executed":executed,"cache_hits":hits,"max_active":peak,"events":events,"remaining_requests":requests,"generation":generation,"scheduler_entered":true}))
}
pub fn execution_run(c:&Value)->Result<Value>{
 if c["action"]=="init"{return run(c);}
 let started=Instant::now();let dir=Path::new(c["path"].as_str().context("path")?);let action=c["action"].as_str().context("action")?;let policy:Value=serde_json::from_slice(&fs::read(dir.join("quota.json"))?)?;
 let q=policy["quota"].as_u64().context("quota")?;ensure!(policy["version"]=="composition/1"&&(32<<20..=1<<30).contains(&q),"quota policy");let reader=matches!(action,"exact"|"query"|"read-output"|"hold");let _writer=if reader{None}else{Some(lock(dir)?)};
 let mut s=Store::open("sqlite",dir,32<<20,u64::MAX)?;s.quota_configure(q)?;let open_ns=started.elapsed().as_nanos()as u64;let recovery=if reader{Value::Null}else{s.quota_recover(q)?};
 let result=match action{
  "capture"=>forest::capture(&mut s,Path::new(c["workspace"].as_str().context("workspace")?),q,c["pause"].as_str()==Some("after_capture"))?,
  "query"=>forest::query(&mut s,&unhex(c["snapshot"].as_str().context("snapshot")?)?,c["name"].as_str().unwrap_or(""))?,
  "seal"=>{let snapshot=unhex(c["snapshot"].as_str().context("snapshot")?)?;let plan=forest::resolve(&mut s,&snapshot,c["plan"].as_str().unwrap_or("plan.json"))?;ensure!(plan.kind=="blob","plan file");let parsed:plan::Plan=serde_json::from_slice(&plan.data)?;parsed.validate()?;
   for node in &parsed.nodes{for name in &node.sources{ensure!(forest::resolve(&mut s,&snapshot,name)?.kind=="blob","source file");}}
   let rt=runtime()?;let ctx=record("exec-context",serde_json::to_vec(&serde_json::to_value(&parsed)?)?,vec![snapshot,rt.id()]);put(&mut s,&[rt,ctx.clone()],&[(binding(&ctx.id(),"//:context")?,bound(&ctx.id()))],q)?;json!({"context":hex(&ctx.id())})
  },
  "build"=>exec_build(&mut s,&unhex(c["context"].as_str().context("context")?)?,q,c)?,
  "exact"=>execution_exact(&mut s,&unhex(c["context"].as_str().context("context")?)?)?.context("exact miss")?,
  "hold"=>{let v=execution_exact(&mut s,&unhex(c["context"].as_str().context("context")?)?)?.context("exact miss")?;let mut held=Vec::new();
   for id in std::iter::once(v["target"].as_str().unwrap()).chain(v["roots"].as_object().unwrap().values().map(|v|v.as_str().unwrap())){let id=unhex(id)?;let loc=s.backend.get(0,&id)?.context("held object missing")?;held.push((id,loc));}
   emit(&json!({"ready":true,"target":v["target"],"roots":v["roots"]}))?;loop{let mut line=String::new();if io::stdin().read_line(&mut line)?==0{break;}match line.trim(){
    "read"=>{let mut ids=Vec::new();for(id,loc)in &held{let r=Record::decode(&s.read_location(loc)?)?;ensure!(r.id()==*id,"held identity changed");ids.push(hex(id));}emit(&json!({"held_ids":ids}))?;},"continue"|"release"=>break,_=>bail!("invalid held reader command")}}
   v
  },
  "read-output"=>{let r=load(&mut s,&unhex(c["artifact"].as_str().context("artifact")?)?,"blob")?;json!({"artifact":hex(&r.id()),"bytes":String::from_utf8(r.data)?})},
  _=>bail!("unknown execution action")
 };
 Ok(json!({"result":result,"inventory":s.quota_inventory(q)?,"recovery":recovery,"open_ns":open_ns,"pack_read_bytes":s.pack_read_bytes,"memory":s.backend.memory()?}))
}
