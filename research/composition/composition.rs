//! Disposable shared-catalog composition; pure actions only.
use anyhow::{bail,ensure,Context,Result};
use fs2::FileExt;
use rusqlite::{Connection,hooks::{AuthAction,AuthContext,Authorization}};
use serde_json::{json,Value};
use std::{collections::BTreeMap,fs::{self,File,OpenOptions},io::{self,Write},path::Path,sync::{Arc,Mutex},time::Instant};
use crate::storage::{self,Backend,Store,Change};
pub fn checkpoint(db:&Connection)->Result<()>{let(b,l,d):(i64,i64,i64)=db.query_row("PRAGMA wal_checkpoint(TRUNCATE)",[],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?)))?;ensure!(b==0&&l<=0&&d<=0,"Backpressure: checkpoint busy");Ok(())}
fn n(c:&Value,k:&str,d:u64)->u64{c[k].as_u64().unwrap_or(d)}
fn emit(v:&Value)->Result<()>{println!("{v}");io::stdout().flush()?;Ok(())}
fn lock(dir:&Path)->Result<File>{let f=OpenOptions::new().create(true).truncate(false).read(true).write(true).open(dir.join("writer.lock"))?;FileExt::try_lock_exclusive(&f).context("Backpressure: writer busy")?;Ok(f)}
pub fn hex(v:&[u8])->String{v.iter().map(|b|format!("{b:02x}")).collect()}
fn unhex(s:&str)->Result<Vec<u8>>{ensure!(s.len()==64&&s.bytes().all(|x|x.is_ascii_hexdigit()),"invalid CAS id");(0..64).step_by(2).map(|i|u8::from_str_radix(&s[i..i+2],16).map_err(Into::into)).collect()}
#[derive(Clone)]struct Record{kind:String,data:Vec<u8>,refs:Vec<Vec<u8>>}
impl Record{
 fn id(&self)->Vec<u8>{unhex(&crate::original_store::identity(&self.kind,&self.data,&self.refs.iter().map(|r|hex(r)).collect::<Vec<_>>())).unwrap()}
 fn encode(&self)->Result<Vec<u8>>{
  ensure!(!self.kind.is_empty()&&self.kind.len()<=64&&self.refs.len()<=64,"invalid record header");
  ensure!(self.refs.iter().all(|r|r.len()==32),"invalid reference");
  let mut v=b"PBC1".to_vec();v.push(self.kind.len()as u8);v.extend((self.data.len()as u64).to_le_bytes());v.extend((self.refs.len()as u32).to_le_bytes());v.extend(self.kind.as_bytes());v.extend(&self.data);for r in &self.refs{v.extend(r);}ensure!(v.len()<=1<<20,"record exceeds chunk bound");Ok(v)
 }
 fn decode(v:&[u8])->Result<Self>{
  ensure!(v.len()>=17&&v.len()<=1<<20&&&v[..4]==b"PBC1","Corrupt: envelope");
  let k=v[4]as usize;let d=u64::from_le_bytes(v[5..13].try_into()?)as usize;let r=u32::from_le_bytes(v[13..17].try_into()?)as usize;
  ensure!(k>0&&k<=64&&r<=64&&d<=1<<20&&17+k+d+32*r==v.len(),"Corrupt: record lengths");
  Ok(Self{kind:std::str::from_utf8(&v[17..17+k])?.into(),data:v[17+k..17+k+d].to_vec(),refs:v[17+k+d..].chunks_exact(32).map(|r|r.to_vec()).collect()})
 }
}
fn record(kind:&str,data:Vec<u8>,refs:Vec<Vec<u8>>)->Record{Record{kind:kind.into(),data,refs}}
fn binding(context:&[u8],label:&str)->Result<Vec<u8>>{ensure!(context.len()==32&&!label.is_empty()&&label.len()<=256,"invalid binding key");let mut k=vec![b'B'];k.extend(context);k.extend((label.len()as u16).to_be_bytes());k.extend(label.as_bytes());Ok(k)}
fn bound(root:&[u8])->Vec<u8>{let mut v=vec![1];v.extend(root);v}
fn load(s:&mut Store,id:&[u8],kind:&str)->Result<Record>{let loc=s.backend.get(0,id)?.context("Unavailable: CAS record")?;let r=Record::decode(&s.read_location(&loc)?)?;ensure!(r.kind==kind&&r.id()==id,"Corrupt: record type or identity");Ok(r)}
fn put(s:&mut Store,records:&[Record],bindings:&[(Vec<u8>,Vec<u8>)],q:u64)->Result<()>{
 let mut rows=Vec::new();let mut extra=Vec::<Change>::new();
 for r in records{let id=r.id();let bytes=r.encode()?;
  if let Some(loc)=s.backend.get(0,&id)?{ensure!(s.read_location(&loc)?==bytes,"Corrupt: immutable record conflict");continue;}
  for child in &r.refs{ensure!(s.backend.get(0,child)?.is_some()||records.iter().any(|r|r.id()==*child),"Unavailable: child");}
  for(i,child)in r.refs.iter().enumerate(){let mut key=id.clone();key.extend((i as u64).to_be_bytes());extra.push((1,key,Some(child.clone())));}
  rows.push((id,bytes));
 }
 for(k,v)in bindings{if let Some(old)=s.backend.get(3,k)?{ensure!(old==*v,"immutable binding conflict");}extra.push((3,k.clone(),Some(v.clone())));}
 s.cas_publish(&rows,&extra,q)
}
fn exact(s:&mut Store,context:&[u8],label:&str)->Result<Option<(Value,Vec<u8>)>>{
 let access=Arc::new(Mutex::new(BTreeMap::<String,u64>::new()));let observed=access.clone();
 let Backend::Sql(db)=&mut s.backend else{bail!("SQLite required")};db.flush_prepared_statement_cache();
 db.authorizer(Some(move|ctx:AuthContext<'_>|{let mut seen=observed.lock().unwrap();let deny=match ctx.action{
  AuthAction::Read{table_name,..}=>{*seen.entry(table_name.into()).or_default()+=1;!matches!(table_name,"cas_records"|"cas_bindings")},
  AuthAction::Insert{..}|AuthAction::Update{..}|AuthAction::Delete{..}=>true,_=>false};if deny{*seen.entry("denied".into()).or_default()+=1;Authorization::Deny}else{Authorization::Allow}}))?;
 let t=Instant::now();let result=(||->Result<Option<(Value,Vec<u8>)>>{
  let Some(v)=s.backend.get(3,&binding(context,label)?)? else{return Ok(None)};
  ensure!(v.len()==33&&v[0]==1,"exact binding revoked or corrupt");let root=&v[1..];let loc=s.backend.get(0,root)?.context("Unavailable: bound root")?;
  let r=Record::decode(&s.read_location(&loc)?)?;ensure!(r.kind=="target"&&r.id()==root&&r.refs==[context.to_vec()]&&r.data.len()==8,"Corrupt: bound target");
  Ok(Some((json!({"hit":true,"root":hex(root),"value":i64::from_le_bytes(r.data.try_into().unwrap()),"evaluator_entered":false,"lookup_ns":t.elapsed().as_nanos()as u64}),loc)))
 })();
 let Backend::Sql(db)=&mut s.backend else{unreachable!()};db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;
 let mut out=result?;if let Some((v,_))=&mut out{v["sql_access"]=json!(*access.lock().unwrap());}Ok(out)
}
pub fn run(c:&Value)->Result<Value>{
 let began=Instant::now();let dir=Path::new(c["path"].as_str().context("path required")?);let action=c["action"].as_str().unwrap_or("inspect");
 if action=="init"{ensure!(!dir.exists(),"fresh directory required");let q=n(c,"quota",128<<20);ensure!((32<<20..=1<<30).contains(&q)&&q%(1<<20)==0,"invalid quota");fs::create_dir(dir)?;let _writer=lock(dir)?;
  let mut f=OpenOptions::new().write(true).create_new(true).open(dir.join("quota.json"))?;f.write_all(serde_json::to_string(&json!({"version":"composition/1","quota":q,"metadata_reserve":storage::metadata_reserve(q)}))?.as_bytes())?;f.sync_all()?;
  let s=Store::open("sqlite",dir,32<<20,u64::MAX)?;s.quota_configure(q)?;s.cas_schema()?;return s.quota_inventory(q);
 }
 let policy:Value=serde_json::from_slice(&fs::read(dir.join("quota.json"))?)?;let q=policy["quota"].as_u64().context("invalid quota")?;
 ensure!(policy["version"]=="composition/1"&&policy["metadata_reserve"]==storage::metadata_reserve(q)&&(32<<20..=1<<30).contains(&q),"invalid policy");
 let reader=matches!(action,"exact"|"hold");let _writer=if reader{None}else{Some(lock(dir)?)};
 let mut s=Store::open("sqlite",dir,32<<20,u64::MAX)?;s.quota_configure(q)?;let open_ns=began.elapsed().as_nanos()as u64;
 let recovery=if reader{Value::Null}else{s.quota_recover(q)?};let context=if let Some(v)=c["context"].as_str(){unhex(v)?}else{vec![]};let label=c["label"].as_str().unwrap_or("//:result");
 let result=match action{
  "seal"=>{let source=Path::new(c["source"].as_str().context("source required")?);ensure!(source.metadata()?.len()<=65536,"source too large");let bytes=fs::read(source)?;ensure!(bytes.len()<=65536,"source grew");
   let base=std::str::from_utf8(&bytes)?.trim().parse::<i64>()?;ensure!((0..=1000000).contains(&base),"invalid source");let shape=c["shape"].as_str().unwrap_or("chain");ensure!(["chain","fanout","hot","branch","failure"].contains(&shape),"invalid shape");let count=n(c,"count",1000);ensure!(count>0&&count<=100000,"invalid count");
   let blob=record("blob",bytes,vec![]);let plan=record("plan",serde_json::to_vec(&json!({"count":count,"shape":shape}))?,vec![blob.id()]);let ctx=record("context",b"composition/v1".to_vec(),vec![plan.id()]);
   put(&mut s,&[blob.clone(),plan.clone(),ctx.clone()],&[(binding(&ctx.id(),"//:context")?,bound(&ctx.id()))],q)?;json!({"context":hex(&ctx.id()),"plan":hex(&plan.id()),"source":hex(&blob.id())})
  },
  "build"=>{if let Some((v,_))=exact(&mut s,&context,label)?{v}else{
   ensure!(!s.quota_pending()?,"Backpressure: relocation pending");
   let ctx=load(&mut s,&context,"context")?;ensure!(ctx.data==b"composition/v1"&&ctx.refs.len()==1,"invalid context");let plan=load(&mut s,&ctx.refs[0],"plan")?;ensure!(plan.refs.len()==1,"invalid plan");let blob=load(&mut s,&plan.refs[0],"blob")?;ensure!(blob.refs.is_empty(),"invalid source");
   let base=std::str::from_utf8(&blob.data)?.trim().parse::<i64>()?;let plan:Value=serde_json::from_slice(&plan.data)?;
   let Backend::Sql(db)=std::mem::replace(&mut s.backend,Backend::Ram(BTreeMap::new()))else{unreachable!()};
   let(db,eval)=crate::evaluator::composed(db,plan["shape"].as_str().context("shape")?,plan["count"].as_i64().context("count")?,base,c)?;s.backend=Backend::Sql(db);storage::fault("composition_after_eval");
   let roots=eval["roots"].as_array().unwrap();let live=roots.iter().find(|r|r["active"]==1&&r["state"]==2);
   if let Some(live)=live{let value=live["value"].as_i64().unwrap();let root=record("target",value.to_le_bytes().to_vec(),vec![context.clone()]);put(&mut s,&[root.clone()],&[(binding(&context,label)?,bound(&root.id()))],q)?;
    json!({"hit":false,"published":true,"root":hex(&root.id()),"value":value,"eval":eval})
   }else{json!({"hit":false,"published":false,"eval":eval})}
  }},
  "exact"|"hold"=>{let(v,loc)=exact(&mut s,&context,label)?.context("exact miss")?;
   if action=="hold"{emit(&json!({"ready":true,"result":v,"location":loc}))?;loop{let mut line=String::new();if io::stdin().read_line(&mut line)?==0{break;}match line.trim(){"read"=>{let r=Record::decode(&s.read_location(&loc)?)?;ensure!(hex(&r.id())==v["root"].as_str().unwrap(),"held record changed");emit(&json!({"root":hex(&r.id()),"value":i64::from_le_bytes(r.data.try_into().map_err(|_|anyhow::anyhow!("bad target"))?)}))?;},"release"=>break,"exit"=>std::process::exit(86),_=>bail!("invalid reader command")}}}v
  },
  "revoke"|"unbind"=>{let k=binding(&context,label)?;let mut v=s.backend.get(3,&k)?.context("missing binding")?;ensure!(v.len()==33,"invalid binding");v[0]=0;s.quota_checkpoint()?;s.backend.apply(&[(3,k,if action=="unbind"{None}else{Some(v)})])?;json!({"changed":true})},
  "seed"=>{let count=n(c,"count",100000);ensure!(count<=1000000,"seed bound");for start in (0..count).step_by(128){let rows:Vec<_>=(start..(start+128).min(count)).map(|i|record("unrelated",i.to_le_bytes().to_vec(),vec![])).collect();put(&mut s,&rows,&[],q)?;}json!({"seeded":count})},
  "logical-gc"=>s.cas_gc()?,"relocate"=>s.quota_relocate(q,n(c,"steps",u64::MAX))?,"gc"=>s.gc()?,
  "inspect"=>{let Backend::Sql(db)=&s.backend else{unreachable!()};let records:i64=db.query_row("SELECT count(*) FROM cas_records",[],|r|r.get(0))?;json!({"records":records,"pending":s.quota_pending()?})},
  _=>bail!("unknown composition action")
 };
 let inventory=s.quota_inventory(q)?;Ok(json!({"result":result,"inventory":inventory,"recovery":recovery,"open_ns":open_ns,"pack_read_bytes":s.pack_read_bytes,"memory":s.backend.memory()?}))
}
