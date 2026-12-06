// Included in storage. MODE is generated per immutable candidate.
pub const CHECKPOINT_MODE:u64=MODE;
impl Store{
 pub fn cas_checkpoint_policy(&self,total:u64,info:&Value)->Result<()>{
  use crate::checkpoint_metrics as m;
  m::bump(&m::CALLS);let(meta,cap,transaction)=m::bounds(total);let db_cap=meta/4;
  let wal=info["files"]["index.db-wal"].as_u64().unwrap_or(0);let shm=info["files"]["index.db-shm"].as_u64().unwrap_or(0);let db_len=info["files"]["index.db"].as_u64().unwrap_or(0);
  let misc=info["metadata_bytes"].as_u64().context("metadata inventory")?.checked_sub(wal+shm+db_len).context("metadata arithmetic")?;
  let shm_bound=((cap/4120+4095)/4096+1)*32768;
  ensure!(db_len<=db_cap&&shm<=meta/8&&shm_bound<=meta/8&&misc<=meta/8&&transaction<=cap,"checkpoint envelope unavailable");
  let Backend::Sql(db)=&self.backend else{bail!("SQLite required")};m::sectors(db)?;m::before(wal);
  let fits=wal.checked_add(transaction).is_some_and(|n|n<=cap);
  let required=CHECKPOINT_MODE==0||!fits||(CHECKPOINT_MODE==2&&wal>=8<<20);
  if required{m::bump(&m::ACTUAL);fault("checkpoint_before");if let Err(error)=self.quota_checkpoint(){m::bump(&m::ERRORS);return Err(error)}fault("checkpoint_after");}
  else{m::bump(&m::SKIPPED);fault("checkpoint_deferred");}
  Ok(())
 }
}
