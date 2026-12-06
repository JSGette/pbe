// Included in the original evaluator module. State-machine methods are reused.
pub fn composed(db:Connection,shape:&str,n:i64,base:i64,c:&Value)->Result<(Connection,Value)>{
 ensure!(n>0&&n<=100000&&base>=0&&base<=1000000,"invalid sealed plan");
 db.execute_batch("CREATE TABLE IF NOT EXISTS nodes(id INTEGER PRIMARY KEY,op INTEGER,a INTEGER,b INTEGER,n INTEGER);
 CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,state INTEGER,pc INTEGER,acc INTEGER,pending INTEGER,refs INTEGER,gen INTEGER);
 CREATE TABLE IF NOT EXISTS ready(seq INTEGER PRIMARY KEY AUTOINCREMENT,id INTEGER UNIQUE);
 CREATE TABLE IF NOT EXISTS waits(child INTEGER,parent INTEGER,slot INTEGER,gen INTEGER,PRIMARY KEY(child,parent,slot)) WITHOUT ROWID;
 CREATE INDEX IF NOT EXISTS waits_parent ON waits(parent,child,slot);
 CREATE TABLE IF NOT EXISTS roots(request INTEGER PRIMARY KEY,node INTEGER,active INTEGER);
 CREATE TABLE IF NOT EXISTS deferred(id INTEGER PRIMARY KEY,threshold INTEGER);
 CREATE TABLE IF NOT EXISTS epoch(id INTEGER PRIMARY KEY,active INTEGER,gen INTEGER);")?;
 crate::composition::checkpoint(&db)?;
 // Single writer owns pure attempts. A crashed attempt is recomputed, never resumed.
 for table in ["waits","ready","deferred","roots","tickets","nodes","epoch"]{
  db.execute(&format!("DELETE FROM {table}"),[])?;crate::composition::checkpoint(&db)?;
 }
 db.execute("INSERT INTO epoch VALUES(1,1,1)",[])?;crate::composition::checkpoint(&db)?;
 let quantum=c["quantum"].as_u64().unwrap_or(128);ensure!(quantum>0&&quantum<=1024,"invalid quantum");
 let mut e=Eval{db,events:0,executed:0,notifications:0,created:0,max_ready:0,max_waits:0,waits:0,ready:0,quantum,no_demand:false,epoch_cancel:true,fenced:false,pool:None,inflight:0,io_completed:0,io_errors:0,atomic_limit:4<<20};
 let prepare=Instant::now();let expected;
 e.db.execute_batch("BEGIN IMMEDIATE")?;
 {
  let mut add=e.db.prepare_cached("INSERT INTO nodes VALUES(?,?,?,?,?)")?;
  match shape{
   "chain"=>{for i in 0..n{if i==n-1{add.execute(params![i,CONST,base,0,0])?;}else{add.execute(params![i,MAP,i+1,1,0])?;}}expected=base+n-1;},
   "fanout"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,CONST,base+i,0,0])?;}expected=n*base+n*(n+1)/2;},
   "hot"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,MAP,n+1,base,0])?;}add.execute(params![n+1,WAIT,1,0,n])?;expected=(base+1)*n;},
   "branch"=>{add.execute(params![0,BRANCH,1,2,3])?;add.execute(params![1,CONST,base%2,0,0])?;add.execute(params![2,CONST,17,0,0])?;add.execute(params![3,CONST,23,0,0])?;expected=if base%2==0{17}else{23};},
   "failure"=>{add.execute(params![0,JOIN,1,0,2])?;add.execute(params![1,FAIL,0,0,0])?;add.execute(params![2,CONST,base,0,0])?;expected=-1;},
   _=>bail!("unsupported sealed shape")
  }
 }
 let requests=c["requests"].as_i64().unwrap_or(1);ensure!(requests>0&&requests<=64,"invalid subscribers");
 for r in 0..requests{e.root(r,0)?;}
 e.db.execute_batch("COMMIT")?;crate::composition::checkpoint(&e.db)?;
 crate::storage::fault("composition_after_seed");
 let prepare_ns=prepare.elapsed().as_nanos()as u64;
 let mut result=e.evaluate(c["cancel_at"].as_u64().unwrap_or(0),c["cancel_all"].as_bool().unwrap_or(false),requests,c)?;
 for r in result["roots"].as_array().unwrap(){if r["active"]==1{if expected>=0{ensure!(r["state"]==2&&r["value"]==expected,"sealed plan oracle mismatch");}else{ensure!(r["state"]==3,"error oracle mismatch");}}}
 result["expected"]=json!(expected);result["prepare_ns"]=json!(prepare_ns);
 Ok((e.db,result))
}
