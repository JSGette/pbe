//! Fixed common admission for records and the standalone process's SQLite heap.
use super::budget::{Budget,Lease};
use anyhow::{ensure,Context,Result};
use rusqlite::ffi;
use serde_json::{json,Value};

struct Partitions {
    root:Budget, records:Budget, record_lease:Option<Lease>, sqlite_lease:Option<Lease>, sqlite_limit:u64,
}
impl Partitions {
    fn new(total:u64,records:u64,sqlite:u64)->Result<Self> {
        ensure!(records>0 && sqlite>=65536 && sqlite<=i64::MAX as u64,"invalid common memory partitions");
        ensure!(records.checked_add(sqlite).is_some_and(|sum|sum<=total),"common memory partitions exceed total");
        let root=Budget::new(total)?;
        let sql=root.try_acquire(sqlite)?.context("SQLite partition admission failed")?;
        let record=root.try_acquire(records)?.context("record partition admission failed")?;
        let domain=record.sub_budget(records)?;
        Ok(Self{root,records:domain,record_lease:Some(record),sqlite_lease:Some(sql),sqlite_limit:sqlite})
    }
    fn close(&mut self) {self.record_lease.take();self.sqlite_lease.take();}
}
struct SqliteGuard {previous_hard:i64,previous_soft:i64,active:bool}
impl SqliteGuard {
    fn install(limit:u64)->Result<Self> {
        // SAFETY: this standalone CLI calls once, before any connection or SQLite
        // worker exists. No custom page cache is installed by this executable.
        unsafe {
            ensure!(ffi::sqlite3_config(ffi::SQLITE_CONFIG_MEMSTATUS,1_i32)==ffi::SQLITE_OK,"SQLite memory status must be configured before initialization");
            ensure!(ffi::sqlite3_config(ffi::SQLITE_CONFIG_PAGECACHE,std::ptr::null_mut::<std::ffi::c_void>(),0_i32,0_i32)==ffi::SQLITE_OK,"SQLite page cache must use accounted heap");
            let previous_soft=ffi::sqlite3_soft_heap_limit64(-1);
            let previous_hard=ffi::sqlite3_hard_heap_limit64(limit as i64);
            ensure!(previous_soft>=0 && previous_hard>=0,"SQLite heap limit unavailable");
            let guard=Self{previous_hard,previous_soft,active:true};
            ensure!(ffi::sqlite3_hard_heap_limit64(-1)==limit as i64,"SQLite hard limit mismatch");
            ensure!(ffi::sqlite3_memory_highwater(0)<=limit as i64,"SQLite initialization exceeded partition");
            Ok(guard)
        }
    }
    fn restore(&mut self) {
        if self.active {
            // SAFETY: all connections are closed before normal cleanup. On
            // setup error no Store exists. Only this process owns these limits.
            unsafe {ffi::sqlite3_hard_heap_limit64(self.previous_hard);ffi::sqlite3_soft_heap_limit64(self.previous_soft);}
            self.active=false;
        }
    }
}
impl Drop for SqliteGuard {fn drop(&mut self){self.restore();}}
pub struct SharedMemory {guard:SqliteGuard,parts:Partitions}
impl SharedMemory {
    pub fn new(total:u64,records:u64,sqlite:u64)->Result<Self> {
        let parts=Partitions::new(total,records,sqlite)?;
        let guard=SqliteGuard::install(sqlite)?;
        Ok(Self{guard,parts})
    }
    pub fn records(&self)->Budget {self.parts.records.clone()}
    fn cache_kib(&self)->i64 {(self.parts.sqlite_limit/4096).clamp(16,i32::MAX as u64) as i64}
    pub fn configure_connection(&self,db:&rusqlite::Connection)->Result<()> {
        let target=-self.cache_kib();
        db.pragma_update(None,"cache_size",target)?;
        let effective:i64=db.pragma_query_value(None,"cache_size",|row|row.get(0))?;
        ensure!(effective==target,"SQLite cache target mismatch");Ok(())
    }
    pub fn finish(mut self)->Result<Value> {
        // SAFETY: status queries have no pointer arguments; reset=0 observes.
        let (current,peak,active)=unsafe {(ffi::sqlite3_memory_used(),ffi::sqlite3_memory_highwater(0),ffi::sqlite3_hard_heap_limit64(-1))};
        let before=self.parts.root.snapshot();let records=self.parts.records.snapshot();
        self.guard.restore();self.parts.close();
        let after=self.parts.root.snapshot();
        let result=json!({"root_before_release":before,"root_after_release":after,"records_after_close":records,
            "sqlite_limit":self.parts.sqlite_limit,"sqlite_cache_target_bytes":self.cache_kib()*1024,"sqlite_after_close":current,"sqlite_peak":peak,"active_hard_limit":active,
            "restored_hard_limit":unsafe{ffi::sqlite3_hard_heap_limit64(-1)},
            "scope":"fixed disjoint record and SQLite heap partitions; excludes Rust control/runtime/producer/stacks/system allocator overhead; not process RSS"});
        ensure!(current==0 && peak>=0 && peak as u64<=self.parts.sqlite_limit && active==self.parts.sqlite_limit as i64 && records.used==0 && after.used==0,"shared_memory_cleanup={result}");
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn checked_partitions_reject_overcommit_overflow_and_invalid_limits() {
        for (total,records,sql) in [(1,1,65536),(u64::MAX,u64::MAX,65536),(100000,0,65536),(100000,1,65535),(u64::MAX,1,u64::MAX)] {
            assert!(Partitions::new(total,records,sql).is_err());
        }
    }
    #[test]
    fn partitions_share_authority_and_release_after_last_child() {
        let mut parts=Partitions::new(65536+100,100,65536).unwrap();
        let root=parts.root.clone();let buffer=parts.records.try_acquire(40).unwrap().unwrap();
        assert_eq!(root.snapshot().used,65636);assert!(root.try_acquire(1).unwrap().is_none());
        parts.close();assert_eq!(root.snapshot().used,100);assert!(parts.records.try_acquire(1).is_err());
        drop(buffer);assert_eq!(root.snapshot().used,0);
    }
}
