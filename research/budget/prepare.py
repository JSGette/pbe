"""Create-only c3 + pg1 + shared admission; preserve all historical builds."""
import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);dest=base/('budget-source-'+a.version);shutil.copytree(base/'build-c3/source',dest)
def edit(name, pairs):
 path=dest/'src'/name;s=path.read_text()
 for old,new in pairs:
  assert s.count(old)==1,(name,old[:100],s.count(old));s=s.replace(old,new)
 path.write_text(s,encoding='utf-8',newline='\n')
for name in ['budget.rs','async_workers.rs','budget_probe.rs']:shutil.copy2(HERE/name,dest/'src'/name)
edit('main.rs',[
 ('mod composition;','mod composition;\nmod budget;\nmod budget_probe;'),
 ('let config:Value=serde_json::from_str(&arg)?;','anyhow::ensure!(arg.len()<=32768,"ResourceExhausted: control request too large");let config:Value=serde_json::from_str(&arg)?;'),
 ('Some("composition")=>composition::run(&config),','Some("composition")=>budget::run(&config),Some("budget-probe")=>budget_probe::run(&config),Some("budget-session")=>budget::session(&config),'),
 ('result["allocation"]=accounting::snapshot();','result["allocation"]=accounting::snapshot();result["memory_budget"]=budget::snapshot();'),
 ('io::stdin().read_line(&mut ack).unwrap();','if let Err(e)=budget::read_line(&mut ack){eprintln!("{e:#}");std::process::exit(2);}')])
path=dest/'src/accounting.rs';path.write_text(path.read_text()+'\npub fn reset_peak(){PEAK.store(LIVE.load(Relaxed),Relaxed);}\n',encoding='utf-8',newline='\n')
edit('storage.rs',[
 ('query_row([key],|r|r.get(0))','query_row([key],|r|crate::budget::bounded_blob(r,0,64))'),
 ('out.push((r.get(0)?,r.get(1)?));','out.push((crate::budget::bounded_blob(r,0,320)?,crate::budget::bounded_blob(r,1,64)?));'),
 ('backend.get(3,b"active-pack")?.map(|v|u32::from_le_bytes(v.try_into().unwrap())).unwrap_or(0)','backend.get(3,b"active-pack")?.map(|v|->Result<u32>{Ok(u32::from_le_bytes(v.try_into().map_err(|_|anyhow::anyhow!("Corrupt: active generation"))?))}).transpose()?.unwrap_or(0)'),
 ('ensure!(off.checked_add(len as u64).is_some_and(|end|end<=file.metadata().map(|m|m.len()).unwrap_or(0)),"Corrupt: pack bounds");','let end=off.checked_add(len as u64).context("Corrupt: pack bounds overflow")?;if len==0{ensure!(end<=file.metadata()?.len(),"Corrupt: pack bounds");}'),
 ('ensure!(n>0,"Unavailable: short pack read");','ensure!(n>0,"Corrupt: pack bounds (short read)");')])
edit('arena.rs', [('count+=1;','count+=1;ensure!(count<=256,"Backpressure: pack count limit");'),
 ('let mut snapshots=Vec::new();','let mut snapshots=Vec::new();let mut snapshots_omitted=0u64;'),
 ('snapshots.push(self.quota_inventory(total)?);','observe_snapshot(&mut snapshots,&mut snapshots_omitted,self.quota_inventory(total)?);')])
path=dest/'src/arena.rs';s=path.read_text();assert s.count('snapshots.push(self.quota_publish(&rows,total,true)?);')==2
s=s.replace('snapshots.push(self.quota_publish(&rows,total,true)?);','observe_snapshot(&mut snapshots,&mut snapshots_omitted,self.quota_publish(&rows,total,true)?);')
assert s.count('"snapshots":snapshots')==3;s=s.replace('"snapshots":snapshots','"snapshots":snapshots,"snapshots_omitted":snapshots_omitted')
s+='\nfn observe_snapshot(rows:&mut Vec<Value>,omitted:&mut u64,value:Value){if rows.len()==32{rows.remove(0);*omitted+=1;}rows.push(value);}\n';path.write_text(s,encoding='utf-8',newline='\n')
edit('cas_store.rs',[('query_map([],|r|r.get(0))','query_map([],|r|crate::budget::bounded_blob(r,0,32))')])
edit('composition.rs',[
 ('&fs::read(dir.join("quota.json"))?','&crate::budget::read_bounded(&dir.join("quota.json"),4096)?'),
 ('let bytes=fs::read(source)?;','let bytes=crate::budget::read_bounded(source,65536)?;'),
 ('["chain","fanout","hot","branch","failure"].contains(&shape)','["chain","fanout","hot","branch","failure","io","hot-io","atomic"].contains(&shape)'),
 ('count>0&&count<=100000','count>0&&count<=if shape=="atomic"{1<<30}else{100000}'),
 ('let plan:Value=serde_json::from_slice(&plan.data)?;','let input_loc=s.backend.get(0,&plan.refs[0])?.context("source locator")?;ensure!(input_loc.len()==48,"invalid source locator");let input=crate::async_workers::CasInput{path:s.dir.join(format!("pack-{:08}.dat",u32::from_le_bytes(input_loc[..4].try_into()?))),offset:u64::from_le_bytes(input_loc[4..12].try_into()?),length:u32::from_le_bytes(input_loc[12..16].try_into()?)as usize,digest:input_loc[16..].try_into()?};let plan:Value=serde_json::from_slice(&plan.data)?;'),
 ('plan["count"].as_i64().context("count")?,base,c)?','plan["count"].as_i64().context("count")?,base,c,input)?'),
 ('io::stdin().read_line(&mut line)?','crate::budget::read_line(&mut line)?'),
 ('"inspect"=>{let Backend::Sql(db)=&s.backend','"heap-exhaust"=>{let Backend::Sql(db)=&s.backend else{unreachable!()};db.execute_batch("BEGIN IMMEDIATE")?;db.execute("INSERT INTO cas_waits(k,v) VALUES(x\'6275646765742d70726f6265\',x\'01\')",[])?;let _:Vec<u8>=db.query_row("SELECT randomblob(?)",[crate::budget::ledger().cap as i64],|r|r.get(0))?;bail!("native heap control unexpectedly succeeded")},\n  "inspect"=>{let Backend::Sql(db)=&s.backend')])
edit('eval_bridge.rs',[
 ('base:i64,c:&Value)->Result<(Connection,Value)>{','base:i64,c:&Value,input:crate::async_workers::CasInput)->Result<(Connection,Value)>{\n let _admission=crate::budget::enter_eval()?;'),
 ('n>0&&n<=100000&&base>=0','n>0&&n<=if shape=="atomic"{1<<30}else{100000}&&base>=0'),
 ('atomic_limit:4<<20','atomic_limit:crate::budget::atomic_limit()'),
 ('let prepare=Instant::now();let expected;','if matches!(shape,"io"|"hot-io"){e.pool=Some(crate::async_workers::Pool::new_cas(c["workers"].as_u64().unwrap_or(4)as usize,input,c["io_delay_ms"].as_u64().unwrap_or(0),c["cpu_iterations"].as_u64().unwrap_or(0))?);}\n let prepare=Instant::now();let expected;'),
 ('_=>bail!("unsupported sealed shape")','"io"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,7,0,0,0])?;}expected=n;},\n   "hot-io"=>{add.execute(params![0,JOIN,1,0,n])?;for i in 1..=n{add.execute(params![i,MAP,n+1,base,0])?;}add.execute(params![n+1,7,0,0,0])?;expected=(base+1)*n;},\n   "atomic"=>{add.execute(params![0,8,0,0,n])?;expected=17*n;},\n   _=>bail!("unsupported sealed shape")'),
 ('result["expected"]=json!(expected);','let join=Instant::now();drop(e.pool.take());result["worker_join_ns"]=json!(join.elapsed().as_nanos()as u64);result["expected"]=json!(expected);')])
edit('evaluator.rs', [('let bytes=vec![17u8;n as usize];','let bytes=crate::budget::atomic(n as usize)?;')])
receipt=dict(parent='immutable c3; pg1 exact-read bounds',version=a.version,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('budget-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
