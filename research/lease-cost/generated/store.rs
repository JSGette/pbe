// Generated diagnostic copy; see instrument.py and instrumentation.json.
use anyhow::{bail, ensure, Context, Result};
use fs2::FileExt;
use rusqlite::{params, Connection, OptionalExtension};
use rusqlite::hooks::{AuthAction, AuthContext, Authorization};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::cell::Cell;
use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

fn hex(data:&[u8])->String {const DIGITS:&[u8]=b"0123456789abcdef";let mut s=String::with_capacity(data.len()*2);for b in data {s.push(DIGITS[(b>>4) as usize] as char);s.push(DIGITS[(b&15) as usize] as char);}s}
pub fn hash(data: &[u8]) -> String { hex(&Sha256::digest(data)) }
fn remove_released_lock(path: &Path) -> Result<()> {
    match fs::remove_file(path) { Ok(())=>Ok(()), Err(e) if e.kind()==std::io::ErrorKind::NotFound=>Ok(()), Err(e)=>Err(e.into()) }
}
pub fn identity(kind: &str, data: &[u8], refs: &[String]) -> String {
    let mut h=Sha256::new();h.update(b"PBE/native-slice/record/v1\0");
    h.update((kind.len() as u64).to_le_bytes());h.update(kind.as_bytes());
    h.update((data.len() as u64).to_le_bytes());h.update(data);
    h.update((refs.len() as u64).to_le_bytes());
    for r in refs { h.update(r.as_bytes()); }
    hex(&h.finalize())
}
pub fn fault(name: &str) {
    if std::env::var("PBE_SLICE_FAILPOINT").ok().as_deref()==Some(name) {
        std::process::exit(if name=="after_commit" {71} else {70});
    }
}

pub struct Store { pub db: Connection, pub reads: Cell<u64>, locks: PathBuf, pub instrument: bool, stages: std::cell::RefCell<BTreeMap<String,(u64,u128)>> }
pub struct Lease { pub root: String, token: String, file: File }
#[derive(Default, Debug, Serialize, Deserialize)]
pub struct Access { pub reads: BTreeMap<String,u64>, pub writes: BTreeMap<String,u64>, pub denied: u64 }
#[derive(Serialize)]
pub struct Lookup { pub lookup_ns: u128, pub integrity_ns: u128, pub sql_access: Access }

impl Store {
    fn timed<T>(&self, name:&str, f:impl FnOnce()->T)->T {
        if !self.instrument {return f();}
        let start=Instant::now();let value=f();let ns=start.elapsed().as_nanos();
        let mut stages=self.stages.borrow_mut();let entry=stages.entry(name.into()).or_insert((0,0));
        entry.0+=1;entry.1+=ns;value
    }
    pub fn take_stages(&self)->BTreeMap<String,(u64,u128)> {std::mem::take(&mut *self.stages.borrow_mut())}

    pub fn open(path: &Path) -> Result<Self> {
        if let Some(parent)=path.parent() { fs::create_dir_all(parent)?; }
        let locks=path.with_extension("leases");fs::create_dir_all(&locks)?;
        ensure!(!fs::symlink_metadata(&locks)?.file_type().is_symlink(),"symlink lease directory");
        let db=Connection::open(path)?;db.busy_timeout(Duration::from_secs(10))?;
        db.execute_batch("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;PRAGMA foreign_keys=ON;PRAGMA mmap_size=0;PRAGMA cache_size=-8192;
            CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,data BLOB NOT NULL,refs BLOB NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS edges(parent TEXT NOT NULL REFERENCES records(id),ordinal INTEGER NOT NULL,child TEXT NOT NULL REFERENCES records(id),PRIMARY KEY(parent,ordinal)) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS edges_child ON edges(child);
            CREATE TABLE IF NOT EXISTS bindings(context TEXT NOT NULL,label TEXT NOT NULL,root TEXT NOT NULL REFERENCES records(id),admitted INTEGER NOT NULL,PRIMARY KEY(context,label)) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS bindings_root ON bindings(root);
            CREATE TABLE IF NOT EXISTS leases(token TEXT PRIMARY KEY,root TEXT NOT NULL REFERENCES records(id)) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS leases_root ON leases(root);")?;
        Ok(Self{db,locks,reads:Cell::new(0),instrument:false,stages:std::cell::RefCell::new(BTreeMap::new())})
    }
    pub fn transaction<T>(&self, f: impl FnOnce()->Result<T>) -> Result<T> {
        self.timed("begin",||self.db.execute_batch("BEGIN IMMEDIATE"))?;
        match f() {
            Ok(value)=> { if let Err(e)=self.timed("commit",||self.db.execute_batch("COMMIT")) {let _=self.db.execute_batch("ROLLBACK");return Err(e.into());} Ok(value) },
            Err(error)=> {let _=self.db.execute_batch("ROLLBACK");Err(error)}
        }
    }
    pub fn put(&self, kind: &str, data: &[u8], refs: &[String]) -> Result<String> {
        ensure!(!self.db.is_autocommit(),"publication requires transaction");
        let id=identity(kind,data,refs);let encoded=serde_json::to_vec(refs)?;
        let old: Option<(String,Vec<u8>,Vec<u8>)>=self.db.query_row("SELECT kind,data,refs FROM records WHERE id=?",[&id],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional()?;
        if let Some(old)=old {ensure!(old==(kind.to_owned(),data.to_vec(),encoded),"immutable record collision");return Ok(id);}
        self.db.execute("INSERT INTO records VALUES (?,?,?,?)",params![id,kind,data,encoded])?;
        if kind=="target" {fault("after_record");}
        for (i,r) in refs.iter().enumerate() {self.db.execute("INSERT INTO edges VALUES (?,?,?)",params![id,i64::try_from(i)?,r])?;}
        if kind=="target" {fault("after_edges");}
        Ok(id)
    }
    pub fn json<T: Serialize>(&self, kind:&str, data:&T, refs:&[String])->Result<String> { self.put(kind,&serde_json::to_vec(data)?,refs) }
    pub fn get(&self, id: &str, expected: &str)->Result<Vec<u8>> {
        self.reads.set(self.reads.get()+1);
        let row: Option<(String,Vec<u8>,Vec<u8>)>=self.db.query_row("SELECT kind,data,refs FROM records WHERE id=?",[id],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional()?;
        let (kind,data,refs)=row.context("missing immutable record")?;
        let refs:Vec<String>=serde_json::from_slice(&refs)?;
        ensure!(kind==expected && identity(&kind,&data,&refs)==id,"record integrity/type mismatch");Ok(data)
    }
    pub fn decode<T: for<'a> Deserialize<'a>>(&self,id:&str,kind:&str)->Result<T> {Ok(serde_json::from_slice(&self.get(id,kind)?)?)}
    pub fn bind(&self, context:&str,label:&str,root:&str)->Result<()> {
        ensure!(!self.db.is_autocommit(),"binding requires transaction");
        let old:Option<String>=self.db.query_row("SELECT root FROM bindings WHERE context=? AND label=?",params![context,label],|r|r.get(0)).optional()?;
        ensure!(old.as_deref().is_none_or(|x|x==root),"conflicting exact binding");
        self.db.execute("INSERT OR IGNORE INTO bindings VALUES (?,?,?,1)",params![context,label,root])?;Ok(())
    }
    fn new_lock(&self)->Result<(String,File)> {
        static NEXT:AtomicU64=AtomicU64::new(0);
        for _ in 0..100 {
            let token=format!("{:x}-{:x}-{:x}",std::process::id(),SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos(),NEXT.fetch_add(1,Ordering::Relaxed));
            match self.timed("file_create",||OpenOptions::new().read(true).write(true).create_new(true).open(self.locks.join(&token))) {
                Ok(mut file)=>{self.timed("file_lock",||FileExt::try_lock_exclusive(&file))?;self.timed("file_write",||file.write_all(token.as_bytes()))?;self.timed("file_sync",||file.sync_all())?;return Ok((token,file));},
                Err(e) if e.kind()==std::io::ErrorKind::AlreadyExists=>continue,
                Err(e)=>return Err(e.into())
            }
        }
        bail!("lease token collision limit")
    }
    pub fn acquire(&mut self,context:&str,label:&str)->Result<(Lease,Vec<u8>,Lookup)> {
        let access=Arc::new(Mutex::new(Access::default()));let observed=access.clone();
        self.db.authorizer(Some(move |ctx:AuthContext<'_>| {
            let mut a=observed.lock().unwrap();let denied=match ctx.action {
                AuthAction::Read{table_name,..}=>{*a.reads.entry(table_name.into()).or_default()+=1;!matches!(table_name,"records"|"bindings"|"leases")},
                AuthAction::Insert{table_name}|AuthAction::Delete{table_name}|AuthAction::Update{table_name,..}=>{*a.writes.entry(table_name.into()).or_default()+=1;table_name!="leases"},
                _=>false
            };
            if denied {a.denied+=1;Authorization::Deny} else {Authorization::Allow}
        }))?;
        let start=Instant::now();let mut token_to_clean=None;
        let attempt=self.transaction(||{
            let root:Option<String>=self.timed("binding",||self.db.query_row("SELECT root FROM bindings WHERE context=? AND label=? AND admitted=1",params![context,label],|r|r.get(0)).optional())?;
            let root=root.context("exact miss: absent/revoked context or label")?;
            let (token,file)=self.new_lock()?;token_to_clean=Some(token.clone());
            fault("after_lockfile");
            self.timed("lease_insert",||self.db.execute("INSERT INTO leases VALUES (?,?)",params![token,root]))?;
            let integrity=Instant::now();let bytes=self.timed("record_get",||self.get(&root,"target"))?;let integrity_ns=integrity.elapsed().as_nanos();
            Ok((Lease{root,token,file},bytes,integrity_ns))
        });
        let elapsed=start.elapsed().as_nanos();
        self.db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;
        match attempt {
            Ok((lease,bytes,integrity_ns))=> { let sql_access=std::mem::take(&mut *access.lock().unwrap());Ok((lease,bytes,Lookup{lookup_ns:elapsed,integrity_ns,sql_access})) },
            Err(e)=>{if let Some(token)=token_to_clean {let _=fs::remove_file(self.locks.join(token));}Err(e)}
        }
    }
    pub fn release(&self,lease:Lease)->Result<u128> {
        let start=Instant::now();self.transaction(||{self.timed("lease_delete",||self.db.execute("DELETE FROM leases WHERE token=?",[&lease.token]))?;Ok(())})?;
        self.timed("file_unlock",||FileExt::unlock(&lease.file))?;self.timed("file_close",||drop(lease.file));self.timed("file_unlink",||remove_released_lock(&self.locks.join(lease.token)))?;Ok(start.elapsed().as_nanos())
    }
    pub fn unbind(&self,context:&str,label:&str,revoke:bool)->Result<usize> {
        self.transaction(||Ok(self.db.execute(if revoke {"UPDATE bindings SET admitted=0 WHERE context=? AND label=?"} else {"DELETE FROM bindings WHERE context=? AND label=?"},params![context,label])?))
    }
    fn recover(&self)->Result<u64> {
        let mut reaped=0;let mut after=String::new();
        loop {
            let row:Option<String>=self.db.query_row("SELECT token FROM leases WHERE token>? ORDER BY token LIMIT 1",[&after],|r|r.get(0)).optional()?;
            let Some(token)=row else {break};after=token.clone();
            ensure!(!token.is_empty() && token.bytes().all(|c|c.is_ascii_hexdigit()||c==b'-'),"invalid lease token");
            let path=self.locks.join(&token);ensure!(fs::symlink_metadata(&path)?.file_type().is_file(),"missing/invalid lease lock; fail closed");
            let mut file=OpenOptions::new().read(true).write(true).open(&path)?;
            match FileExt::try_lock_exclusive(&file) {
                Ok(())=>{
                    let mut contents=String::new();file.read_to_string(&mut contents)?;ensure!(contents==token,"lease identity mismatch");
                    self.db.execute("DELETE FROM leases WHERE token=?",[&token])?;reaped+=1;
                    // Keep the lock file: orphan-file cleanup happens after SQL commit.
                },
                Err(e) if e.raw_os_error()==fs2::lock_contended_error().raw_os_error()=>{},
                Err(e)=>return Err(e.into())
            }
        }
        Ok(reaped)
    }
    pub fn gc(&self)->Result<serde_json::Value> {
        let start=Instant::now();let (reaped,removed)=self.transaction(||{
            let reaped=self.recover()?;
            self.db.execute_batch("CREATE TEMP TABLE live(id TEXT PRIMARY KEY) WITHOUT ROWID;
                WITH RECURSIVE reach(id) AS (SELECT root FROM bindings UNION SELECT root FROM leases UNION SELECT child FROM edges JOIN reach ON parent=reach.id) INSERT INTO live SELECT id FROM reach;
                DELETE FROM edges WHERE parent NOT IN (SELECT id FROM live);")?;
            let removed=self.db.execute("DELETE FROM records WHERE id NOT IN (SELECT id FROM live)",[])?;
            self.db.execute_batch("DROP TABLE live")?;Ok((reaped,removed))
        })?;
        // Serialize orphan-file cleanup with acquisitions. Never unlink a live inode.
        self.transaction(||{
            for entry in fs::read_dir(&self.locks)? {
                let entry=entry?;let token=entry.file_name().to_string_lossy().to_string();
                ensure!(entry.file_type()?.is_file(),"unexpected lease directory entry");
                let exists:bool=self.db.query_row("SELECT EXISTS(SELECT 1 FROM leases WHERE token=?)",[&token],|r|r.get(0))?;
                if exists {continue;}
                let file=match OpenOptions::new().read(true).write(true).open(entry.path()) {
                    Ok(file)=>file,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>continue,Err(e)=>return Err(e.into())
                };
                match FileExt::try_lock_exclusive(&file) {
                    Ok(())=>{drop(file);remove_released_lock(&entry.path())?;},
                    Err(e) if e.raw_os_error()==fs2::lock_contended_error().raw_os_error()=>{},
                    Err(e)=>return Err(e.into())
                }
            }
            Ok(())
        })?;
        Ok(serde_json::json!({"reaped_leases":reaped,"removed_records":removed,"gc_ns":start.elapsed().as_nanos()}))
    }
    pub fn counts(&self)->Result<serde_json::Value> {
        let mut out=BTreeMap::new();for table in ["records","edges","bindings","leases"] {let n:i64=self.db.query_row(&format!("SELECT count(*) FROM {table}"),[],|r|r.get(0))?;out.insert(table,n);}
        Ok(serde_json::to_value(out)?)
    }
}
