//! Minimal typed, nonrecursive disk-state interpreter. No graph-sized Rust map.
use anyhow::{bail,ensure,Result};
use rusqlite::{params,Connection,OptionalExtension};
use serde_json::{json,Value};
use std::{path::Path,time::Instant};

const CONST:i64=0;const MAP:i64=1;const JOIN:i64=2;const BRANCH:i64=3;const STREAM:i64=4;const FAIL:i64=5;const WAIT:i64=6;
// state: 0 runnable, 1 waiting, 2 done, 3 error, 4 cancelled, 5 delivering.
struct Ticket {state:i64,pc:i64,acc:i64,pending:i64,refs:i64,generation:i64}
pub struct Eval {db:Connection,events:u64,executed:u64,notifications:u64,created:u64,max_ready:i64,max_waits:i64,waits:i64,ready:i64,quantum:u64,no_demand:bool,epoch_cancel:bool,fenced:bool,pool:Option<crate::async_workers::Pool>,inflight:u64,io_completed:u64,io_errors:u64,atomic_limit:u64}
impl Eval{
 fn open(path:&Path,ram:bool,budget:u64,quantum:u64)->Result<Self>{
  ensure!(budget>=64&&quantum>0&&quantum<=4096,"invalid evaluator profile");
  let db=if ram{Connection::open_in_memory()?}else{Connection::open(path)?};
  db.execute_batch(&format!("PRAGMA journal_mode={};PRAGMA synchronous=FULL;PRAGMA mmap_size=0;PRAGMA cache_size=-{};PRAGMA temp_store=FILE;
   CREATE TABLE nodes(id INTEGER PRIMARY KEY,op INTEGER,a INTEGER,b INTEGER,n INTEGER);
   CREATE TABLE tickets(id INTEGER PRIMARY KEY,state INTEGER,pc INTEGER,acc INTEGER,pending INTEGER,refs INTEGER,gen INTEGER);
   CREATE TABLE ready(seq INTEGER PRIMARY KEY AUTOINCREMENT,id INTEGER UNIQUE);
   CREATE TABLE waits(child INTEGER,parent INTEGER,slot INTEGER,gen INTEGER,PRIMARY KEY(child,parent,slot)) WITHOUT ROWID;
   CREATE INDEX waits_parent ON waits(parent,child,slot);
   CREATE TABLE roots(request INTEGER PRIMARY KEY,node INTEGER,active INTEGER);
   CREATE TABLE deferred(id INTEGER PRIMARY KEY,threshold INTEGER);
   CREATE TABLE epoch(id INTEGER PRIMARY KEY,active INTEGER,gen INTEGER);
   INSERT INTO epoch VALUES (1,1,1);
   ",if ram{"MEMORY"}else{"WAL"},budget*1024/4))?;
  Ok(Self{db,events:0,executed:0,notifications:0,created:0,max_ready:0,max_waits:0,waits:0,ready:0,quantum,no_demand:false,epoch_cancel:false,fenced:false,pool:None,inflight:0,io_completed:0,io_errors:0,atomic_limit:budget*(1<<20)/8})
 }
 fn queue(&mut self,id:i64)->Result<()>{let n=self.db.prepare_cached("INSERT OR IGNORE INTO ready(id) VALUES (?)")?.execute([id])?;self.ready+=n as i64;self.max_ready=self.max_ready.max(self.ready);Ok(())}
 fn ticket(&self,id:i64)->Result<Ticket>{self.db.prepare_cached("SELECT state,pc,acc,pending,refs,gen FROM tickets WHERE id=?")?.query_row([id],|r|Ok(Ticket{state:r.get(0)?,pc:r.get(1)?,acc:r.get(2)?,pending:r.get(3)?,refs:r.get(4)?,generation:r.get(5)?})).map_err(Into::into)}
 fn attach(&mut self,id:i64)->Result<()> {
  let added=self.db.prepare_cached("INSERT OR IGNORE INTO tickets VALUES (?,0,0,0,0,0,1)")?.execute([id])?;
  if added>0{self.created+=1;self.queue(id)?;}
  self.db.prepare_cached("UPDATE tickets SET refs=refs+1 WHERE id=?")?.execute([id])?;
  Ok(())
 }
 fn root(&mut self,request:i64,node:i64)->Result<()>{self.attach(node)?;self.db.prepare_cached("INSERT INTO roots VALUES (?,?,1)")?.execute(params![request,node])?;Ok(())}
 fn wait(&mut self,parent:i64,child:i64,slot:i64)->Result<()> {
  let parent_gen=self.ticket(parent)?.generation;self.attach(child)?;let t=self.ticket(child)?;
  if t.state==2{self.db.prepare_cached("UPDATE tickets SET acc=acc+?,pc=pc+1 WHERE id=?")?.execute(params![t.acc,parent])?;self.db.prepare_cached("UPDATE tickets SET refs=refs-1 WHERE id=?")?.execute([child])?;self.queue(parent)?;}
  else if t.state==3||t.state==4{self.fail(parent)?;self.db.prepare_cached("UPDATE tickets SET refs=refs-1 WHERE id=?")?.execute([child])?;}
  else{self.db.prepare_cached("INSERT INTO waits VALUES (?,?,?,?)")?.execute(params![child,parent,slot,parent_gen])?;
   self.db.prepare_cached("UPDATE tickets SET pending=pending+1,pc=pc+1 WHERE id=?")?.execute([parent])?;self.waits+=1;self.max_waits=self.max_waits.max(self.waits);
   let threshold:Option<i64>=self.db.prepare_cached("SELECT threshold FROM deferred WHERE id=?")?.query_row([child],|r|r.get(0)).optional()?;
   if threshold.is_some_and(|n|t.refs>=n){self.db.prepare_cached("DELETE FROM deferred WHERE id=?")?.execute([child])?;self.complete(child,1)?;}
  }Ok(())
 }
 fn complete_at(&mut self,id:i64,value:i64,generation:i64)->Result<()> {let changed=self.db.prepare_cached("UPDATE tickets SET state=5,acc=? WHERE id=? AND gen=? AND state<2 AND (SELECT active FROM epoch WHERE id=1)=1 AND (SELECT gen FROM epoch WHERE id=1)=?")?.execute(params![value,id,generation,generation])?;if changed==0{return Ok(());}self.executed+=1;self.queue(id)}
 fn complete(&mut self,id:i64,value:i64)->Result<()> {self.complete_at(id,value,self.ticket(id)?.generation)}
 fn fail(&mut self,id:i64)->Result<()>{self.db.prepare_cached("UPDATE tickets SET state=3 WHERE id=?")?.execute([id])?;self.queue(id)}
 fn release_children(&mut self,id:i64)->Result<bool>{
  let rows:Vec<(i64,i64)>=self.db.prepare_cached("SELECT child,slot FROM waits WHERE parent=? LIMIT 128")?.query_map([id],|r|Ok((r.get(0)?,r.get(1)?)))?.collect::<rusqlite::Result<_>>()?;
  for(child,slot)in &rows{self.db.prepare_cached("DELETE FROM waits WHERE child=? AND parent=? AND slot=?")?.execute(params![child,id,slot])?;self.waits-=1;
   self.db.prepare_cached("UPDATE tickets SET refs=refs-1 WHERE id=?")?.execute([child])?;let t=self.ticket(*child)?;
   if t.refs==0&&t.state<2{self.db.prepare_cached("UPDATE tickets SET state=4,gen=gen+1 WHERE id=?")?.execute([child])?;self.queue(*child)?;}}
  Ok(rows.len()==128)
 }
 fn deliver(&mut self,id:i64,t:&Ticket)->Result<()> {
  let rows:Vec<(i64,i64,i64)>=self.db.prepare_cached("SELECT parent,slot,gen FROM waits WHERE child=? LIMIT 128")?.query_map([id],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?)))?.collect::<rusqlite::Result<_>>()?;
  for(parent,slot,generation)in &rows{self.db.prepare_cached("DELETE FROM waits WHERE child=? AND parent=? AND slot=?")?.execute(params![id,parent,slot])?;self.waits-=1;self.notifications+=1;
   self.db.prepare_cached("UPDATE tickets SET refs=refs-1 WHERE id=?")?.execute([id])?;
   let pt=self.ticket(*parent)?;if pt.generation!=*generation||pt.state>=2{continue;}
   if t.state==5||t.state==2{self.db.prepare_cached("UPDATE tickets SET pending=pending-1,acc=acc+? WHERE id=?")?.execute(params![t.acc,parent])?;self.queue(*parent)?;}else{self.fail(*parent)?;}
  }
  if rows.len()==128{self.queue(id)?;}else if t.state==5{self.db.prepare_cached("UPDATE tickets SET state=2 WHERE id=?")?.execute([id])?;}
  if t.state==3||t.state==4{self.db.prepare_cached("DELETE FROM deferred WHERE id=?")?.execute([id])?;}
  if (t.state==3||t.state==4)&&self.release_children(id)?{self.queue(id)?;}Ok(())
 }
 fn step(&mut self,id:i64)->Result<()> {
  let t=self.ticket(id)?;if t.state>=2{return self.deliver(id,&t);}
  if self.no_demand{self.db.prepare_cached("UPDATE tickets SET state=4,gen=gen+1 WHERE id=?")?.execute([id])?;return self.deliver(id,&self.ticket(id)?);}
  let node:Option<(i64,i64,i64,i64)>=self.db.prepare_cached("SELECT op,a,b,n FROM nodes WHERE id=?")?.query_row([id],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?))).optional()?;
  let Some((op,a,b,n))=node else{return self.fail(id)};
  match op{
   CONST=>self.complete(id,a)?,FAIL=>self.fail(id)?,
   MAP=>{if t.pc==0{self.wait(id,a,0)?;}else if t.pending==0{self.complete(id,t.acc+b)?;}},
   JOIN|STREAM=>{if t.pc<n{self.wait(id,a+t.pc,t.pc)?;self.queue(id)?;}else if t.pending==0{self.complete(id,t.acc)?;}},
   BRANCH=>{if t.pc==0{self.wait(id,a,0)?;}else if t.pc==1&&t.pending==0{let selected=if t.acc%2==0{b}else{n};self.db.prepare_cached("UPDATE tickets SET acc=0 WHERE id=?")?.execute([id])?;self.wait(id,selected,1)?;}else if t.pc==2&&t.pending==0{self.complete(id,t.acc)?;}},
   WAIT=>{if t.refs>=n{self.complete(id,a)?;}else{self.db.prepare_cached("INSERT OR REPLACE INTO deferred VALUES (?,?)")?.execute(params![id,n])?;}},
   7=>{if t.pc==0{let pool=self.pool.as_ref().ok_or_else(||anyhow::anyhow!("I/O workers not configured"))?;if pool.submit(id,t.generation){self.inflight+=1;self.db.prepare_cached("UPDATE tickets SET state=1,pc=1 WHERE id=?")?.execute([id])?;}else{self.queue(id)?;}}},
   8=>{ensure!(n>=0&&(n as u64)<=self.atomic_limit,"ResourceExhausted: atomic value {} exceeds reservation {}",n,self.atomic_limit);let bytes=vec![17u8;n as usize];let sum=bytes.iter().map(|x|*x as i64).sum();self.complete(id,sum)?;},
   _=>bail!("unknown typed opcode {op}")
  }Ok(())
 }
 fn cancel(&mut self,request:i64)->Result<()> {let node:Option<i64>=self.db.prepare_cached("SELECT node FROM roots WHERE request=? AND active=1")?.query_row([request],|r|r.get(0)).optional()?;
  if let Some(node)=node{self.db.prepare_cached("UPDATE roots SET active=0 WHERE request=?")?.execute([request])?;self.db.prepare_cached("UPDATE tickets SET refs=refs-1 WHERE id=?")?.execute([node])?;
   let t=self.ticket(node)?;if t.refs==0&&t.state<2{self.db.prepare_cached("UPDATE tickets SET state=4,gen=gen+1 WHERE id=?")?.execute([node])?;self.queue(node)?;}}
  let active:i64=self.db.query_row("SELECT count(*) FROM roots WHERE active=1",[],|r|r.get(0))?;self.no_demand=active==0;
  if self.no_demand&&self.epoch_cancel{self.db.execute("UPDATE epoch SET active=0,gen=gen+1 WHERE id=1 AND active=1",[])?;self.fenced=true;}Ok(())
 }
 fn finish_io(&mut self,message:crate::async_workers::Completion)->Result<()> {self.inflight-=1;self.io_completed+=1;match message.result{Ok(value)=>{self.complete_at(message.id,value,message.generation)?;let executed=self.executed;self.complete_at(message.id,value,message.generation)?;ensure!(executed==self.executed,"duplicate completion executed twice");},Err(_)=>{self.io_errors+=1;let changed=self.db.prepare_cached("UPDATE tickets SET state=3 WHERE id=? AND gen=? AND state<2 AND (SELECT active FROM epoch WHERE id=1)=1 AND (SELECT gen FROM epoch WHERE id=1)=?")?.execute(params![message.id,message.generation,message.generation])?;if changed>0{self.queue(message.id)?;}}}Ok(())}
 fn evaluate(&mut self,cancel_at:u64,cancel_all:bool,requests:i64,config:&Value)->Result<Value>{
  let start=Instant::now();let mut cycles=0;let mut cancelled=false;let mut cancellation_ns=None;let mut cancel_time=None;let mut created_at_cancel=None;let mut executed_at_cancel=None;
  let tiny_at=config["tiny_at"].as_u64();let reserved=config["scheduler"].as_str()==Some("reserved");let mut tiny_started=None;let mut tiny_latencies=[None;10];
  loop{self.db.execute_batch("BEGIN IMMEDIATE")?;let mut events=0;
   while let Some(message)=self.pool.as_ref().and_then(|pool|pool.poll()){self.finish_io(message)?;}
   while events<self.quantum{if !cancelled&&cancel_at>0&&self.events>=cancel_at{cancel_time=Some(Instant::now());for request in 0..if cancel_all{requests}else{1}{self.cancel(request)?;}cancelled=true;created_at_cancel=Some(self.created);executed_at_cancel=Some(self.executed);}
    if self.fenced{break;}
    if tiny_started.is_none()&&tiny_at.is_some_and(|at|self.events>=at){tiny_started=Some(Instant::now());for i in 0..10{self.root(1000+i,-1-i)?;}}
    let node:Option<i64>=if reserved{let small=self.events%8==0;let predicate=if small{"id<0"}else{"id>=0"};
     self.db.prepare_cached(&format!("DELETE FROM ready WHERE seq=COALESCE((SELECT min(seq) FROM ready WHERE {predicate}),(SELECT min(seq) FROM ready)) RETURNING id"))?.query_row([],|r|r.get(0)).optional()?
    }else{self.db.prepare_cached("DELETE FROM ready WHERE seq=(SELECT min(seq) FROM ready) RETURNING id")?.query_row([],|r|r.get(0)).optional()?};
    match node{Some(id)=>{self.ready-=1;self.step(id)?;self.events+=1;events+=1;},None=>break}
   }self.db.execute_batch("COMMIT")?;
   if let Some(t)=tiny_started{for i in 0..10{if tiny_latencies[i].is_none()&&self.ticket(-1-i as i64)?.state==2{tiny_latencies[i]=Some(t.elapsed().as_nanos()as u64);}}}
   if self.fenced{if let Some(pool)=&self.pool{pool.stop();}cancellation_ns=cancel_time.map(|t|t.elapsed().as_nanos()as u64);break;}
   if events==0&&self.inflight>0{if let Some(message)=self.pool.as_ref().and_then(|pool|pool.wait()){self.db.execute_batch("BEGIN IMMEDIATE")?;self.finish_io(message)?;self.db.execute_batch("COMMIT")?;}continue;}
   if events==0{let pending:i64=self.db.query_row("SELECT count(*) FROM tickets WHERE state<2 AND refs>0",[],|r|r.get(0))?;
    if pending>0{let deferred:i64=self.db.query_row("SELECT count(*) FROM deferred",[],|r|r.get(0))?;ensure!(deferred==0,"unsatisfied external I/O barrier (not a cycle)");
     self.db.execute_batch("BEGIN IMMEDIATE")?;self.db.execute("UPDATE tickets SET state=3 WHERE state<2",[])?;self.db.execute("INSERT OR IGNORE INTO ready(id) SELECT id FROM tickets WHERE state=3",[])?;self.ready=self.db.query_row("SELECT count(*) FROM ready",[],|r|r.get(0))?;self.db.execute_batch("COMMIT")?;cycles+=1;continue;}
    if let Some(t)=cancel_time{cancellation_ns=Some(t.elapsed().as_nanos()as u64);}break;
   }
  }
  let roots:Vec<Value>=self.db.prepare("SELECT r.request,r.active,t.state,t.acc FROM roots r JOIN tickets t ON t.id=r.node ORDER BY r.request")?.query_map([],|r|Ok(json!({"request":r.get::<_,i64>(0)?,"active":r.get::<_,i64>(1)?,"state":r.get::<_,i64>(2)?,"value":r.get::<_,i64>(3)?})))?.collect::<rusqlite::Result<_>>()?;
  let stored_waiting:i64=self.db.query_row("SELECT count(*) FROM waits",[],|r|r.get(0))?;let waiting=if self.fenced{0}else{stored_waiting};
  ensure!(waiting==0,"terminal evaluation retained wait edges");
  let mut late_rejected=false;let mut late_generation=None;if self.fenced{let pending:Option<i64>=self.db.query_row("SELECT id FROM tickets WHERE state<2 LIMIT 1",[],|r|r.get(0)).optional()?;
   let id=match pending{Some(id)=>id,None=>self.db.query_row("SELECT node FROM roots ORDER BY request LIMIT 1",[],|r|r.get(0))?};let before=self.ticket(id)?;late_generation=Some(before.generation);let executions=self.executed;self.complete_at(id,1234567,1)?;late_rejected=self.ticket(id)?.acc==before.acc&&self.executed==executions;ensure!(late_rejected,"late completion bypassed epoch fence");}
  Ok(json!({"wall_ns":start.elapsed().as_nanos()as u64,"events":self.events,"executed":self.executed,"tickets":self.created,"notifications":self.notifications,"max_ready_rows":self.max_ready,"max_wait_rows":self.max_waits,"cycles":cycles,"cancelled":cancelled,"cancellation_ns":cancellation_ns,"admitted_after_cancel":created_at_cancel.map(|n|self.created-n),"executed_after_cancel":executed_at_cancel.map(|n|self.executed-n),"remaining_waits":waiting,"stored_wait_rows":stored_waiting,"epoch_fenced":self.fenced,"late_completion_rejected":late_rejected,"late_probe_ticket_generation":late_generation,"roots":roots,"tiny_latencies_ns":tiny_latencies,"scheduler":if reserved{"reserved-1-in-8"}else{"fifo"},"io_completed":self.io_completed,"io_errors":self.io_errors,"worker_peak_active":self.pool.as_ref().map(|pool|pool.peak.load(std::sync::atomic::Ordering::Relaxed)),"worker_completed":self.pool.as_ref().map(|pool|pool.completed.load(std::sync::atomic::Ordering::Relaxed)),"sqlite_peak":unsafe{rusqlite::ffi::sqlite3_memory_highwater(0)}}))
 }
}
pub fn run(c:&Value)->Result<Value>{
 let n=c["count"].as_i64().unwrap_or(1000);let shape=c["shape"].as_str().unwrap_or("chain");let requests=c["requests"].as_i64().unwrap_or(1);ensure!(n>0&&requests>0&&requests<=64,"invalid graph dimensions");
 let mut e=Eval::open(Path::new(c["path"].as_str().unwrap()),c["ram"].as_bool().unwrap_or(false),c["budget_mib"].as_u64().unwrap_or(512),c["quantum"].as_u64().unwrap_or(1024))?;
 e.epoch_cancel=c["cancel_mode"].as_str()==Some("epoch");
 let preparation=Instant::now();e.db.execute_batch("BEGIN IMMEDIATE")?;
 let mut root=0;let expected;
 if let Some(graph)=c["graph"].as_str(){ensure!(shape=="chain"&&(n==1000||n==10000),"sparse inventory supports fixed 1k/10k chain");
  e.db.execute("ATTACH DATABASE ? AS graph",[graph])?;e.db.execute_batch("CREATE TEMP VIEW nodes AS SELECT * FROM graph.nodes")?;root=10000-n;expected=n;
 }else if let Some(nodes)=c["nodes"].as_array(){let mut add=e.db.prepare_cached("INSERT INTO nodes VALUES (?,?,?,?,?)")?;
  for node in nodes{let v=node.as_array().ok_or_else(||anyhow::anyhow!("bad node"))?;ensure!(v.len()==5,"node arity");add.execute(params![v[0].as_i64().unwrap(),v[1].as_i64().unwrap(),v[2].as_i64().unwrap(),v[3].as_i64().unwrap(),v[4].as_i64().unwrap()])?;}
  expected=c["expected"].as_i64().unwrap();
 }else{let mut add=e.db.prepare_cached("INSERT INTO nodes VALUES (?,?,?,?,?)")?;
  match shape{
   "chain"=>{for i in 0..n{if i==n-1{add.execute(params![i,CONST,1,0,0])?;}else{add.execute(params![i,MAP,i+1,1,0])?;}}expected=n;},
   "fanin"|"fanout"|"stream"=>{add.execute(params![0,if shape=="stream"{STREAM}else{JOIN},1,0,n])?;for i in 1..=n{add.execute(params![i,CONST,i,0,0])?;}expected=n*(n+1)/2;},
   "hot"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,MAP,n+1,1,0])?;}add.execute(params![n+1,WAIT,1,0,n])?;expected=2*n;},
   "cycle"=>{for i in 0..n{add.execute(params![i,MAP,(i+1)%n,1,0])?;}expected=-1;},
   "branch"=>{add.execute(params![0,BRANCH,1,2,3])?;add.execute(params![1,CONST,n%2,0,0])?;add.execute(params![2,CONST,17,0,0])?;add.execute(params![3,CONST,23,0,0])?;expected=if n%2==0{17}else{23};},
   "failure"=>{add.execute(params![0,JOIN,1,0,2])?;add.execute(params![1,FAIL,0,0,0])?;add.execute(params![2,CONST,1,0,0])?;expected=-1;},
   "missing"=>{add.execute(params![0,MAP,1,0,0])?;expected=-1;},
   "bipartite"=>{let width=c["width"].as_i64().unwrap_or(1000);ensure!(width>0,"invalid width");add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,JOIN,n+1,0,width])?;}for i in 1..=width{add.execute(params![n+i,CONST,i,0,0])?;}expected=n*width*(width+1)/2;},
   "diamonds"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{let branch=n+1+2*(i-1);let leaf=3*n+i;add.execute(params![i,JOIN,branch,0,2])?;add.execute(params![branch,MAP,leaf,1,0])?;add.execute(params![branch+1,MAP,leaf,2,0])?;add.execute(params![leaf,CONST,1,0,0])?;}expected=5*n;},
   "io"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,7,0,0,0])?;}expected=if c["expect_io_error"].as_bool().unwrap_or(false){-1}else{n};},
   "hot-io"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,MAP,n+1,1,0])?;}add.execute(params![n+1,7,0,0,0])?;expected=2*n;},
   "atomic"=>{add.execute(params![0,8,0,0,n])?;expected=17*n;},
   _=>bail!("unknown graph shape {shape}")
  }
 }
 if let Some(path)=c["io_path"].as_str(){let workers=c["workers"].as_u64().unwrap_or(1)as usize;ensure!([1,4,8,16].contains(&workers),"invalid worker count");e.pool=Some(crate::async_workers::Pool::new(workers,Path::new(path).to_owned(),c["io_delay_ms"].as_u64().unwrap_or(2),c["cpu_iterations"].as_u64().unwrap_or(0)));}
 if c["tiny_at"].is_u64(){for i in 0..10{e.db.execute("INSERT INTO nodes VALUES (?,0,17,0,0)",[-1-i])?;}}
 if !c["tiny_only"].as_bool().unwrap_or(false){for request in 0..requests{e.root(request,root)?;}}e.db.execute_batch("COMMIT")?;let prepare_ns=preparation.elapsed().as_nanos()as u64;
 let mut result=e.evaluate(c["cancel_at"].as_u64().unwrap_or(0),c["cancel_all"].as_bool().unwrap_or(false),requests,c)?;
 for root in result["roots"].as_array().unwrap(){if root["active"]==1{let expected=if root["request"].as_i64().unwrap()>=1000{17}else{expected};if expected>=0{ensure!(root["state"]==2&&root["value"]==expected,"closed-form oracle mismatch: {root}, expected {expected}");}else{ensure!(root["state"]==3,"error oracle mismatch");}}}
 result["expected"]=json!(expected);result["prepare_ns"]=json!(prepare_ns);result["shape"]=json!(shape);Ok(result)
}

pub fn reap(c:&Value)->Result<Value>{let mut db=Connection::open(c["path"].as_str().unwrap())?;db.execute_batch("PRAGMA synchronous=FULL;PRAGMA cache_size=-16384;PRAGMA mmap_size=0")?;
 let active:i64=db.query_row("SELECT active FROM epoch WHERE id=1",[],|r|r.get(0))?;ensure!(active==0,"cannot reap live epoch");let start=Instant::now();let tx=db.transaction()?;let mut removed=serde_json::Map::new();
 for table in ["waits","ready","deferred","tickets"]{let n=tx.execute(&format!("DELETE FROM {table}"),[])?;removed.insert(table.into(),json!(n));}tx.commit()?;db.execute_batch("PRAGMA wal_checkpoint(TRUNCATE)")?;
 Ok(json!({"removed":removed,"reclaim_ns":start.elapsed().as_nanos()as u64,"scope":"physical row reclamation after epoch fence; DB file vacuum not included"}))
}

pub fn inspect(c:&Value)->Result<Value>{let db=Connection::open(c["path"].as_str().unwrap())?;let(active,generation):(i64,i64)=db.query_row("SELECT active,gen FROM epoch WHERE id=1",[],|r|Ok((r.get(0)?,r.get(1)?)))?;
 let stored:i64=db.query_row("SELECT count(*) FROM waits",[],|r|r.get(0))?;let pending:i64=db.query_row("SELECT count(*) FROM tickets WHERE state<2",[],|r|r.get(0))?;
 Ok(json!({"epoch_active":active,"epoch_generation":generation,"stored_wait_rows":stored,"active_wait_rows":if active==0{0}else{stored},"active_pending_tickets":if active==0{0}else{pending},"status_if_token_generation_1":if active==0||generation!=1{"Cancelled"}else{"Current"}}))}

pub fn seed_inventory(c:&Value)->Result<Value>{
 let path=Path::new(c["path"].as_str().unwrap());let mut db=Connection::open(path)?;db.execute_batch("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;PRAGMA cache_size=-32768;PRAGMA mmap_size=0;CREATE TABLE IF NOT EXISTS nodes(id INTEGER PRIMARY KEY,op INTEGER,a INTEGER,b INTEGER,n INTEGER)")?;
 let start=c["start"].as_i64().unwrap_or(0);let count=c["count"].as_i64().unwrap();let begin=Instant::now();let mut offset=start;
 while offset<start+count{let tx=db.transaction()?;{let mut q=tx.prepare("INSERT INTO nodes VALUES (?,?,?,?,0)")?;for i in offset..(offset+4096).min(start+count){if i<9999{q.execute(params![i,MAP,i+1,1])?;}else{q.execute(params![i,CONST,1,0])?;}}}tx.commit()?;offset+=4096;}
 Ok(json!({"nodes":count,"start":start,"wall_ns":begin.elapsed().as_nanos()as u64}))
}
