// Same CAS publication protocol; bounded resumable garbage collection.
impl Store{
 pub fn cas_schema(&self)->Result<()>{
  let Backend::Sql(db)=&self.backend else{bail!("SQLite required")};
  db.execute_batch("CREATE INDEX IF NOT EXISTS cas_edges_parent ON cas_edges(substr(k,1,32)); CREATE TABLE IF NOT EXISTS cas_live(id BLOB PRIMARY KEY,scanned INTEGER) WITHOUT ROWID; CREATE INDEX IF NOT EXISTS cas_live_pending ON cas_live(scanned,id);")?;self.quota_checkpoint()
 }
 pub fn cas_publish(&mut self,rows:&[Row],extra:&[Change],total:u64)->Result<()>{
  ensure!(!self.quota_pending()?,"Backpressure: relocation pending");let bytes=rows.iter().map(|(_,v)|v.len()as u64).sum();self.quota_admit(total,bytes,false)?;self.quota_checkpoint()?;
  let end=self.pack_bytes.checked_add(bytes).context("pack end overflow")?;let mut changes=extra.to_vec();changes.push((3,END.to_vec(),Some(end.to_le_bytes().to_vec())));self.publish(rows,&changes)?;self.quota_inventory(total)?;Ok(())
 }
 pub fn cas_gc(&mut self)->Result<Value>{
  fs2::FileExt::unlock(&self.lifetime)?;if fs2::FileExt::try_lock_exclusive(&self.lifetime).is_err(){fs2::FileExt::lock_shared(&self.lifetime)?;return Ok(json!({"deferred_pinned":true}));}
  let result=(||->Result<Value>{
   self.quota_checkpoint()?;let Backend::Sql(db)=&mut self.backend else{bail!("SQLite required")};
   fn sweep(db:&Connection,sql:&str,fault_name:&str)->Result<u64>{let mut total=0;loop{let n=db.execute(sql,[])?;crate::composition::checkpoint(db)?;total+=n as u64;if n==0{break;}fault(fault_name);}Ok(total)}
   sweep(db,"DELETE FROM cas_live WHERE id IN(SELECT id FROM cas_live LIMIT 1024)","scale_gc_reset")?;
   // Scan bindings in bounded pages, including revoked owners. Only B keys own roots.
   let mut cursor=Vec::<u8>::new();
   loop{
    let rows:Vec<(Vec<u8>,Vec<u8>)>=db.prepare("SELECT k,v FROM cas_bindings WHERE k>? AND substr(k,1,1)=x'42' ORDER BY k LIMIT 128")?.query_map([&cursor],|r|Ok((crate::budget::bounded_blob(r,0,320)?,crate::budget::bounded_blob(r,1,64)?)))?.collect::<rusqlite::Result<_>>()?;
    if rows.is_empty(){break;}let tx=db.transaction()?;for(_,v)in &rows{ensure!(v.len()==33,"Corrupt: root binding");tx.execute("INSERT OR IGNORE INTO cas_live VALUES(?,0)",[&v[1..]])?;}tx.commit()?;crate::composition::checkpoint(db)?;cursor=rows.last().unwrap().0.clone();
   }
   let mut marked=0u64;
   loop{
    let tx=db.transaction()?;let mut processed=0;
    for _ in 0..1024{
     let id:Option<Vec<u8>>=tx.prepare_cached("SELECT id FROM cas_live WHERE scanned=0 ORDER BY id LIMIT 1")?.query_row([],|r|crate::budget::bounded_blob(r,0,32)).optional()?;let Some(id)=id else{break;};
     let exists:bool=tx.prepare_cached("SELECT EXISTS(SELECT 1 FROM cas_records WHERE k=?)")?.query_row([&id],|r|r.get(0))?;ensure!(exists,"Corrupt: reachable record missing");tx.prepare_cached("INSERT OR IGNORE INTO cas_live SELECT v,0 FROM cas_edges WHERE substr(k,1,32)=?")?.execute([&id])?;tx.prepare_cached("UPDATE cas_live SET scanned=1 WHERE id=?")?.execute([&id])?;processed+=1;
    }
    tx.commit()?;marked+=processed;crate::composition::checkpoint(db)?;if processed==0{break;}fault("scale_gc_mark");
   }
   fn sweep_range(db:&Connection,table:&str,parent:&str)->Result<u64>{
    let mut cursor=Vec::<u8>::new();let mut total=0;
    loop{let keys:Vec<Vec<u8>>=db.prepare(&format!("SELECT k FROM {table} WHERE k>? ORDER BY k LIMIT 1024"))?.query_map([&cursor],|r|crate::budget::bounded_blob(r,0,320))?.collect::<rusqlite::Result<_>>()?;let Some(last)=keys.last()else{break;};
     total+=db.execute(&format!("DELETE FROM {table} WHERE k>? AND k<=? AND {parent} NOT IN(SELECT id FROM cas_live)"),params![cursor,last])? as u64;crate::composition::checkpoint(db)?;cursor=last.clone();fault("scale_gc_sweep");
    }Ok(total)
   }
   sweep_range(db,"cas_edges","substr(k,1,32)")?;
   let removed=sweep_range(db,"cas_records","k")?;
   sweep(db,"DELETE FROM cas_live WHERE id IN(SELECT id FROM cas_live LIMIT 1024)","scale_gc_finish")?;
   Ok(json!({"deferred_pinned":false,"marked":marked,"removed":removed,"transaction_rows":1024}))
  })();fs2::FileExt::unlock(&self.lifetime)?;fs2::FileExt::lock_shared(&self.lifetime)?;result
 }
}
