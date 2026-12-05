//! Disposable one-root session. Store, schema and durability remain unchanged.
use crate::store::{Access,Lease,Lookup,Store};
use anyhow::{ensure,Context,Result};
use rusqlite::{params,OptionalExtension,hooks::{AuthAction,AuthContext,Authorization}};
use std::{sync::{Arc,Mutex},time::Instant};

pub const MAX_REQUESTS:usize=1024;
pub struct ReadSession<'a> {store:&'a mut Store,lease:Option<Lease>,context:String,label:String,remaining:usize}
impl<'a> ReadSession<'a> {
    pub fn open(store:&'a mut Store,context:&str,label:&str,limit:usize)->Result<(Self,Vec<u8>,Lookup)> {
        ensure!((1..=MAX_REQUESTS).contains(&limit),"session request limit must be 1..1024");
        let (lease,bytes,lookup)=store.acquire(context,label)?;
        Ok((Self{store,lease:Some(lease),context:context.into(),label:label.into(),remaining:limit-1},bytes,lookup))
    }
    pub fn root(&self)->&str {&self.lease.as_ref().expect("live session").root}
    pub fn read(&mut self)->Result<(Vec<u8>,Lookup)> {self.read_with_admission_hook(||Ok(()))}
    // Test seam: a deterministic interprocess barrier after admission and before get.
    pub fn read_with_admission_hook(&mut self,hook:impl FnOnce()->Result<()>)->Result<(Vec<u8>,Lookup)> {
        ensure!(self.remaining>0,"session request budget exhausted");self.remaining-=1;
        let access=Arc::new(Mutex::new(Access::default()));let observed=access.clone();
        self.store.db.authorizer(Some(move |ctx:AuthContext<'_>| {
            let mut a=observed.lock().unwrap();let denied=match ctx.action {
                AuthAction::Read{table_name,..}=>{*a.reads.entry(table_name.into()).or_default()+=1;!matches!(table_name,"records"|"bindings")},
                AuthAction::Insert{table_name}|AuthAction::Delete{table_name}|AuthAction::Update{table_name,..}=>{*a.writes.entry(table_name.into()).or_default()+=1;true},
                _=>false
            };
            if denied {a.denied+=1;Authorization::Deny} else {Authorization::Allow}
        }))?;
        let start=Instant::now();let attempt=(||->Result<(Vec<u8>,u128)>{
            let admitted:Option<String>=self.store.db.query_row("SELECT root FROM bindings WHERE context=? AND label=? AND admitted=1",params![self.context,self.label],|r|r.get(0)).optional()?;
            let admitted=admitted.context("exact miss: absent/revoked context or label")?;
            ensure!(admitted==self.root(),"session root changed; reacquire required");
            hook()?;
            let get=Instant::now();let bytes=self.store.get(self.root(),"target")?;Ok((bytes,get.elapsed().as_nanos()))
        })();let lookup_ns=start.elapsed().as_nanos();
        self.store.db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;
        let (bytes,integrity_ns)=attempt?;let sql_access=std::mem::take(&mut *access.lock().unwrap());
        Ok((bytes,Lookup{lookup_ns,integrity_ns,sql_access}))
    }
    pub fn close(mut self)->Result<u128> {self.store.release(self.lease.take().expect("live session"))}
}
impl Drop for ReadSession<'_> {
    fn drop(&mut self) {if let Some(lease)=self.lease.take(){let _=self.store.release(lease);}}
}
