// Included in storage. All mutators require the adapter's exclusive writer lock.
impl Store{
 pub fn cas_schema(&self)->Result<()>{
  let Backend::Sql(db)=&self.backend else{bail!("SQLite required")};
  db.execute_batch("CREATE INDEX IF NOT EXISTS cas_edges_parent ON cas_edges(substr(k,1,32));
   CREATE TABLE IF NOT EXISTS cas_live(id BLOB PRIMARY KEY,scanned INTEGER) WITHOUT ROWID;
   CREATE INDEX IF NOT EXISTS cas_live_pending ON cas_live(scanned,id);")?;self.quota_checkpoint()
 }
 pub fn cas_publish(&mut self,rows:&[Row],extra:&[Change],total:u64)->Result<()>{
  ensure!(!self.quota_pending()?,"Backpressure: relocation pending");
  let bytes=rows.iter().map(|(_,v)|v.len()as u64).sum();self.quota_admit(total,bytes,false)?;self.quota_checkpoint()?;
  let end=self.pack_bytes.checked_add(bytes).context("pack end overflow")?;
  let mut changes=extra.to_vec();changes.push((3,END.to_vec(),Some(end.to_le_bytes().to_vec())));
  self.publish(rows,&changes)?;self.quota_inventory(total)?;Ok(())
 }
 pub fn cas_gc(&mut self)->Result<Value>{
  fs2::FileExt::unlock(&self.lifetime)?;
  if fs2::FileExt::try_lock_exclusive(&self.lifetime).is_err(){fs2::FileExt::lock_shared(&self.lifetime)?;return Ok(json!({"deferred_pinned":true}));}
  let result=(||->Result<Value>{
   self.quota_checkpoint()?;let Backend::Sql(db)=&mut self.backend else{bail!("SQLite required")};
   db.execute("DELETE FROM cas_live",[])?;crate::composition::checkpoint(db)?;
   db.execute("INSERT OR IGNORE INTO cas_live SELECT substr(v,2,32),0 FROM cas_bindings WHERE substr(k,1,1)=x'42' AND length(v)=33",[])?;
   crate::composition::checkpoint(db)?;let mut marked=0;
   loop{
    let ids:Vec<Vec<u8>>=db.prepare("SELECT id FROM cas_live WHERE scanned=0 ORDER BY id LIMIT 128")?.query_map([],|r|r.get(0))?.collect::<rusqlite::Result<_>>()?;
    if ids.is_empty(){break;}
    let tx=db.transaction()?;
    for id in &ids{
     let exists:bool=tx.query_row("SELECT EXISTS(SELECT 1 FROM cas_records WHERE k=?)",[id],|r|r.get(0))?;ensure!(exists,"Corrupt: reachable record missing");
     tx.execute("INSERT OR IGNORE INTO cas_live SELECT v,0 FROM cas_edges WHERE substr(k,1,32)=?",[id])?;
     tx.execute("UPDATE cas_live SET scanned=1 WHERE id=?",[id])?;
    }
    tx.commit()?;marked+=ids.len();crate::composition::checkpoint(db)?;
   }
   let tx=db.transaction()?;
   tx.execute("DELETE FROM cas_edges WHERE substr(k,1,32) NOT IN(SELECT id FROM cas_live)",[])?;
   let removed=tx.execute("DELETE FROM cas_records WHERE k NOT IN(SELECT id FROM cas_live)",[])?;
   tx.execute("DELETE FROM cas_live",[])?;tx.commit()?;crate::composition::checkpoint(db)?;
   Ok(json!({"deferred_pinned":false,"marked":marked,"removed":removed}))
  })();
  fs2::FileExt::unlock(&self.lifetime)?;fs2::FileExt::lock_shared(&self.lifetime)?;result
 }
}
