//! Standalone trusted leaf lifetime and generation fencing, not an RSS quota.
// This module is shared by two binaries; each intentionally uses only its half.
// Also avoids the pinned Linux rustc 1.94 dead-code diagnostic ICE (v1 receipt).
#![allow(dead_code)]
use anyhow::{Context, Result, ensure};
use fs2::FileExt;
use std::fs::{File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

fn read_id(file: &mut File) -> Result<u64> {
    file.seek(SeekFrom::Start(0))?;
    let mut bytes=Vec::new();file.take(65).read_to_end(&mut bytes)?;
    ensure!(bytes.len()<=64,"invalid generation metadata");
    Ok(std::str::from_utf8(&bytes)?.trim().parse().context("invalid generation metadata")?)
}
pub struct GenerationLease { _file: File, pub id: u64 }
impl GenerationLease {
    pub fn join(path: &Path, expected: u64) -> Result<Self> {
        pause("worker-before-generation-join")?;
        let mut file=OpenOptions::new().read(true).write(true).open(path)?;
        FileExt::lock_shared(&file)?;
        ensure!(read_id(&mut file)?==expected,"stale worker generation");
        pause("worker-after-generation-join")?;
        Ok(Self{_file:file,id:expected})
    }
}
pub struct Recovery {
    _coordinator: File, _generation: File, pub path: PathBuf, pub id: u64,
}
impl Recovery {
    pub fn open(path: &Path) -> Result<Self> {
        std::fs::create_dir_all(path)?;
        let path=path.canonicalize()?;
        let coordinator=OpenOptions::new().read(true).write(true).create(true).truncate(false).open(path.join("coordinator.lock"))?;
        FileExt::try_lock_exclusive(&coordinator).context("recovery coordinator already active")?;
        let generation_path=path.join("generation");
        let fresh=!generation_path.exists();
        let mut generation=OpenOptions::new().read(true).write(true).create(true).truncate(false).open(&generation_path)?;
        let start=Instant::now();
        loop {
            match FileExt::try_lock_exclusive(&generation) {
                Ok(())=>break,
                Err(error) if error.raw_os_error()==fs2::lock_contended_error().raw_os_error()=>{
                    ensure!(start.elapsed()<Duration::from_secs(30),"prior generation owners still live");
                    std::thread::sleep(Duration::from_millis(2));
                },
                Err(error)=>return Err(error.into()),
            }
        }
        let previous=if fresh {0}else{read_id(&mut generation)?};
        let id=previous.checked_add(1).context("generation overflow")?;
        generation.set_len(0)?;generation.seek(SeekFrom::Start(0))?;
        writeln!(generation,"{id}")?;generation.sync_all()?;
        FileExt::unlock(&generation)?;
        FileExt::lock_shared(&generation)?;
        Ok(Self{_coordinator:coordinator,_generation:generation,path:generation_path,id})
    }
}

#[cfg(feature="lifecycle-probe")]
pub fn pause(point: &str) -> Result<()> {
    if std::env::var("PBE_LIFETIME_PAUSE").ok().as_deref()!=Some(point) {return Ok(());}
    let dir=PathBuf::from(std::env::var_os("PBE_LIFETIME_MARKERS").context("probe marker directory missing")?);
    let marker=dir.join(format!("{point}-{}.json",std::process::id()));
    let mut file=OpenOptions::new().write(true).create_new(true).open(&marker)?;
    writeln!(file,"{{\"point\":\"{point}\",\"pid\":{}}}",std::process::id())?;file.sync_all()?;
    while !marker.with_extension("continue").exists() {std::thread::sleep(Duration::from_millis(2));}
    Ok(())
}
#[cfg(not(feature="lifecycle-probe"))]
pub fn pause(_point: &str) -> Result<()> {Ok(())}

#[cfg(target_os="linux")]
pub struct Containment;
#[cfg(target_os="linux")]
impl Containment {
    pub fn new() -> Result<Self> {Ok(Self)}
    pub fn name(&self) -> &'static str {"linux-pdeathsig-sigkill-parent-recheck"}
    pub fn prepare(&self,command:&mut Command) {
        use std::os::unix::process::CommandExt;
        unsafe extern "C" {fn prctl(option:i32,...)->i32;fn getppid()->i32;fn _exit(status:i32)->!;}
        let expected=std::process::id() as i32;
        // SAFETY: pre_exec only performs syscalls; no allocation, locks or Rust
        // unwinding. This single-threaded supervisor owns the spawning thread.
        unsafe {command.pre_exec(move || {
            if prctl(1,9_u64,0_u64,0_u64,0_u64)!=0 {return Err(std::io::Error::last_os_error());}
            if getppid()!=expected {_exit(125);}
            Ok(())
        });}
    }
    pub fn finish(self) -> Result<()> {Ok(())}
}

#[cfg(windows)]
mod windows {
    use super::*;
    use std::ffi::c_void;
    type Handle=*mut c_void;
    #[repr(C)] #[derive(Default)]
    struct Basic {process_time:i64,job_time:i64,flags:u32,min_working:usize,max_working:usize,active:u32,affinity:usize,priority:u32,scheduling:u32}
    #[repr(C)] #[derive(Default)]
    struct Extended {basic:Basic,io:[u64;6],process_memory:usize,job_memory:usize,peak_process:usize,peak_job:usize}
    #[link(name="kernel32")]
    unsafe extern "system" {
        fn CreateJobObjectW(attributes:*const c_void,name:*const u16)->Handle;
        fn SetInformationJobObject(job:Handle,class:i32,info:*const c_void,length:u32)->i32;
        fn AssignProcessToJobObject(job:Handle,process:Handle)->i32;
        fn GetCurrentProcess()->Handle;
        fn CloseHandle(handle:Handle)->i32;
    }
    pub struct Containment {handle:Handle}
    impl Containment {
        pub fn new()->Result<Self> {
            // SAFETY: C-layout structures and synchronous kernel calls. NULL
            // security attributes create a noninheritable, unnamed handle.
            unsafe {
                let handle=CreateJobObjectW(std::ptr::null(),std::ptr::null());
                ensure!(!handle.is_null(),"CreateJobObject: {}",std::io::Error::last_os_error());
                let mut limits=Extended::default();limits.basic.flags=0x2000;
                if SetInformationJobObject(handle,9,&limits as *const _ as *const c_void,std::mem::size_of::<Extended>() as u32)==0 {
                    let error=std::io::Error::last_os_error();CloseHandle(handle);return Err(error.into());
                }
                if AssignProcessToJobObject(handle,GetCurrentProcess())==0 {
                    let error=std::io::Error::last_os_error();CloseHandle(handle);return Err(error.into());
                }
                Ok(Self{handle})
            }
        }
        pub fn name(&self)->&'static str {"windows-inherited-private-kill-on-close-job"}
        pub fn prepare(&self,_command:&mut Command) {}
        pub fn finish(self)->Result<()> {
            // Called only after every direct trusted leaf has been reaped. This
            // process itself is a member, so disarm before explicitly closing.
            unsafe {
                let limits=Extended::default();
                ensure!(SetInformationJobObject(self.handle,9,&limits as *const _ as *const c_void,std::mem::size_of::<Extended>() as u32)!=0,"disarm Job Object failed");
                ensure!(CloseHandle(self.handle)!=0,"close Job Object failed");
            }
            Ok(())
        }
    }
    // Intentionally no Drop: error/abort paths retain the handle until process
    // termination. OS closes it and kills members. There is one per CLI run.
}
#[cfg(windows)] pub use windows::Containment;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn generation_lock_and_stale_owner() {
        let dir=std::env::temp_dir().join(format!("pbe-generation-unit-{}",std::process::id()));
        std::fs::create_dir(&dir).unwrap();
        let first=Recovery::open(&dir).unwrap();
        assert!(Recovery::open(&dir).is_err());
        let lease=GenerationLease::join(&first.path,first.id).unwrap();
        assert!(GenerationLease::join(&first.path,first.id+1).is_err());
        drop(lease);drop(first);
        let second=Recovery::open(&dir).unwrap();assert_eq!(second.id,2);drop(second);
        std::fs::write(dir.join("generation"),"broken").unwrap();assert!(Recovery::open(&dir).is_err());
        // Remove only this test's known files and then its empty private folder.
        std::fs::remove_file(dir.join("generation")).unwrap();std::fs::remove_file(dir.join("coordinator.lock")).unwrap();std::fs::remove_dir(dir).unwrap();
    }
}
