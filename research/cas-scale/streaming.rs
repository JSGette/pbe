// Included in evaluator; same state machine, bounded seed/reap transactions.
fn clear_table(db:&Connection,table:&str)->Result<u64>{
 let key=match table{"waits"=>"(child,parent,slot)","ready"=>"seq","roots"=>"request",_=>"id"};
 let selected=key.trim_matches(['(',')']);let sql=format!("DELETE FROM {table} WHERE {key} IN(SELECT {selected} FROM {table} LIMIT 1024)");let mut total=0;
 loop{let n=db.execute(&sql,[])?;total+=n as u64;crate::composition::checkpoint(db)?;if n==0{break;}crate::storage::fault("scale_during_reap");}Ok(total)
}
fn seed_node(db:&Connection,add:&mut rusqlite::Statement<'_>,writes:&mut u64,id:i64,op:i64,a:i64,b:i64,n:i64)->Result<()>{
 add.execute(params![id,op,a,b,n])?;*writes+=1;
 if *writes%1024==0{db.execute_batch("COMMIT")?;crate::composition::checkpoint(db)?;crate::storage::fault("scale_after_seed_batch");db.execute_batch("BEGIN IMMEDIATE")?;}Ok(())
}
