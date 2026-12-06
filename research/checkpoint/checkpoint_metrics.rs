use anyhow::{ensure,Context,Result};
use rusqlite::{ffi,Connection};
use serde_json::{json,Value};
use std::sync::atomic::{AtomicU64,Ordering};
pub static CALLS:AtomicU64=AtomicU64::new(0);
pub static ACTUAL:AtomicU64=AtomicU64::new(0);
pub static SKIPPED:AtomicU64=AtomicU64::new(0);
pub static ERRORS:AtomicU64=AtomicU64::new(0);
static PRE_WAL:AtomicU64=AtomicU64::new(0);
static WAL:AtomicU64=AtomicU64::new(0);
static META:AtomicU64=AtomicU64::new(0);
static OWNED:AtomicU64=AtomicU64::new(0);
static SECTOR:AtomicU64=AtomicU64::new(0);
static QUOTA:AtomicU64=AtomicU64::new(0);
pub fn bump(v:&AtomicU64){v.fetch_add(1,Ordering::Relaxed);}
pub fn before(wal:u64){PRE_WAL.fetch_max(wal,Ordering::Relaxed);}
pub fn observe(info:&Value){WAL.fetch_max(info["files"]["index.db-wal"].as_u64().unwrap_or(0),Ordering::Relaxed);META.fetch_max(info["metadata_bytes"].as_u64().unwrap_or(0),Ordering::Relaxed);OWNED.fetch_max(info["owned_file_bytes"].as_u64().unwrap_or(0),Ordering::Relaxed);}
pub fn bounds(q:u64)->(u64,u64,u64){let m=q/4;let d=m/4;(m,m/2,32+(d/4096)*4120+(1<<20))}
pub fn sectors(db:&Connection)->Result<()>{
 // Borrow file handles only while this connection lives; never retain pointers.
 unsafe{
  for op in [ffi::SQLITE_FCNTL_FILE_POINTER,ffi::SQLITE_FCNTL_JOURNAL_POINTER]{
   let mut file:*mut ffi::sqlite3_file=std::ptr::null_mut();
   ensure!(ffi::sqlite3_file_control(db.handle(),c"main".as_ptr(),op,&mut file as *mut _ as *mut std::ffi::c_void)==ffi::SQLITE_OK,"file-pointer inspection failed");
   if file.is_null(){ensure!(op==ffi::SQLITE_FCNTL_JOURNAL_POINTER,"missing main file");continue;}
   let methods=(*file).pMethods;ensure!(!methods.is_null(),"missing VFS methods");let size=(*methods).xSectorSize.context("missing sector method")?(file);
   ensure!((512..=65536).contains(&size),"unsupported VFS sector size");SECTOR.fetch_max(size as u64,Ordering::Relaxed);
  }
 }Ok(())
}
pub fn configure(db:&Connection,q:u64)->Result<()>{
 ensure!(rusqlite::version_number()>=3011000,"unsupported SQLite WAL version");
 for(name,want)in [("synchronous",2i64),("cache_spill",0),("wal_autocheckpoint",0),("page_size",4096)]{let actual:i64=db.query_row(&format!("PRAGMA {name}"),[],|r|r.get(0))?;ensure!(actual==want,"checkpoint policy PRAGMA mismatch: {name}");}
 unsafe{let mut vfs:*mut ffi::sqlite3_vfs=std::ptr::null_mut();ensure!(ffi::sqlite3_file_control(db.handle(),c"main".as_ptr(),ffi::SQLITE_FCNTL_VFS_POINTER,&mut vfs as *mut _ as *mut std::ffi::c_void)==ffi::SQLITE_OK&&!vfs.is_null(),"VFS inspection failed");let name=std::ffi::CStr::from_ptr((*vfs).zName).to_str()?;ensure!(matches!(name,"unix"|"win32"),"unsupported VFS: {name}");}
 sectors(db)?;QUOTA.store(q,Ordering::Relaxed);Ok(())
}
pub fn value(mode:u64)->Value{let q=QUOTA.load(Ordering::Relaxed);let(m,w,t)=bounds(q);json!({"mode":mode,"calls":CALLS.load(Ordering::Relaxed),"actual":ACTUAL.load(Ordering::Relaxed),"skipped":SKIPPED.load(Ordering::Relaxed),"errors":ERRORS.load(Ordering::Relaxed),"pre_wal_peak":PRE_WAL.load(Ordering::Relaxed),"wal_peak":WAL.load(Ordering::Relaxed),"metadata_peak":META.load(Ordering::Relaxed),"owned_peak":OWNED.load(Ordering::Relaxed),"sector_max":SECTOR.load(Ordering::Relaxed),"quota":q,"metadata_reserve":m,"wal_cap":w,"transaction_reserve":t,"sqlite_version":rusqlite::version()})}
