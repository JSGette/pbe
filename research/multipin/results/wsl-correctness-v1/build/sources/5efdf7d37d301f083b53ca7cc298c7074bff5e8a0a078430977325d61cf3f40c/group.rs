// Included in the Store module to reuse its private lease primitives unchanged.
pub const GROUP_LIMIT:usize=1024;
pub struct PinGroup<'a>{store:&'a mut Store,lease:Option<Lease>,context:String,members:Vec<(String,String)>,remaining:usize}
#[derive(Serialize)] pub struct PinStats {pub pin_ns:u128,pub group_id:String,pub members:usize,pub retained_key_bytes:usize,pub sql_access:Access}
#[derive(Serialize)] pub struct GroupClose {pub release_ns:u128,pub reclaim_ns:u128,pub reclaimed:bool}
impl<'a> PinGroup<'a> {
    pub fn open(store:&'a mut Store,context:&str,labels:&[String])->Result<(Self,PinStats)> {
        ensure!((1..=GROUP_LIMIT).contains(&labels.len()),"group size must be 1..1024");
        ensure!(context.len()<=4096 && labels.iter().map(String::len).sum::<usize>()<=65536,"group key byte budget exceeded");
        ensure!(labels.iter().collect::<std::collections::BTreeSet<_>>().len()==labels.len(),"duplicate group label");
        let access=Arc::new(Mutex::new(Access::default()));let observed=access.clone();
        store.db.authorizer(Some(move |ctx:AuthContext<'_>| {
            let mut a=observed.lock().unwrap();let denied=match ctx.action {
                AuthAction::Read{table_name,..}=>{*a.reads.entry(table_name.into()).or_default()+=1;!matches!(table_name,"records"|"edges"|"bindings"|"leases")},
                AuthAction::Insert{table_name}|AuthAction::Delete{table_name}|AuthAction::Update{table_name,..}=>{*a.writes.entry(table_name.into()).or_default()+=1;!matches!(table_name,"records"|"edges"|"leases")},
                _=>false
            };if denied{a.denied+=1;Authorization::Deny}else{Authorization::Allow}
        }))?;
        let start=Instant::now();let mut cleanup=None;
        let result=store.transaction(||{
            let mut members=Vec::with_capacity(labels.len());
            for label in labels {
                let root:Option<String>=store.db.query_row("SELECT root FROM bindings WHERE context=? AND label=? AND admitted=1",params![context,label],|r|r.get(0)).optional()?;
                let root=root.context("exact miss: absent/revoked group member")?;
                ensure!(root.len()==64&&root.bytes().all(|b|b.is_ascii_hexdigit()),"invalid root identity length");members.push((label.clone(),root));
            }
            let refs=members.iter().map(|(_,root)|root.clone()).collect::<Vec<_>>();
            let group=store.put("pin-group",b"group-v1",&refs)?;fault("after_group_record");
            let (token,file)=store.new_lock()?;cleanup=Some(token.clone());fault("after_lockfile");
            store.db.execute("INSERT INTO leases VALUES (?,?)",params![token,group])?;
            fault("after_group_lease");Ok((Lease{root:group,token,file},members))
        });
        store.db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;
        match result {
            Ok((lease,members))=>{
                fault("after_group_commit");let retained_key_bytes=context.len()+members.iter().map(|(l,r)|l.len()+r.len()).sum::<usize>();
                let stats=PinStats{pin_ns:start.elapsed().as_nanos(),group_id:lease.root.clone(),members:members.len(),retained_key_bytes,sql_access:std::mem::take(&mut *access.lock().unwrap())};
                Ok((Self{store,lease:Some(lease),context:context.into(),members,remaining:GROUP_LIMIT},stats))
            },
            Err(e)=>{if let Some(token)=cleanup{let _=fs::remove_file(store.locks.join(token));}Err(e)}
        }
    }
    pub fn roots(&self)->Vec<String>{self.members.iter().map(|(_,r)|r.clone()).collect()}
    pub fn read(&mut self,index:usize)->Result<(Vec<u8>,Lookup)>{self.read_with_hook(index,||Ok(()))}
    pub fn read_with_hook(&mut self,index:usize,hook:impl FnOnce()->Result<()>)->Result<(Vec<u8>,Lookup)>{
        ensure!(index<self.members.len(),"group index out of bounds");ensure!(self.remaining>0,"group read budget exhausted");self.remaining-=1;
        let access=Arc::new(Mutex::new(Access::default()));let observed=access.clone();
        self.store.db.authorizer(Some(move |ctx:AuthContext<'_>|{
            let mut a=observed.lock().unwrap();let denied=match ctx.action {
                AuthAction::Read{table_name,..}=>{*a.reads.entry(table_name.into()).or_default()+=1;!matches!(table_name,"records"|"bindings")},
                AuthAction::Insert{table_name}|AuthAction::Delete{table_name}|AuthAction::Update{table_name,..}=>{*a.writes.entry(table_name.into()).or_default()+=1;true},_=>false
            };if denied{a.denied+=1;Authorization::Deny}else{Authorization::Allow}
        }))?;
        let start=Instant::now();let attempt=(||->Result<(Vec<u8>,u128)>{
            let (label,root)=&self.members[index];
            let admitted:Option<String>=self.store.db.query_row("SELECT root FROM bindings WHERE context=? AND label=? AND admitted=1",params![self.context,label],|r|r.get(0)).optional()?;
            ensure!(admitted.context("exact miss: absent/revoked group member")?==*root,"group root changed; reacquire required");
            hook()?;let get=Instant::now();let bytes=self.store.get(root,"target")?;Ok((bytes,get.elapsed().as_nanos()))
        })();let lookup_ns=start.elapsed().as_nanos();self.store.db.authorizer(None::<fn(AuthContext<'_>)->Authorization>)?;
        let (bytes,integrity_ns)=attempt?;Ok((bytes,Lookup{lookup_ns,integrity_ns,sql_access:std::mem::take(&mut *access.lock().unwrap())}))
    }
    fn finish(&mut self)->Result<GroupClose>{
        let lease=self.lease.take().context("group already closed")?;let id=lease.root.clone();
        let release_ns=self.store.release(lease)?;fault("after_group_release");
        let start=Instant::now();let reclaimed=self.store.transaction(||{
            let live:bool=self.store.db.query_row("SELECT EXISTS(SELECT 1 FROM leases WHERE root=?1) OR EXISTS(SELECT 1 FROM bindings WHERE root=?1) OR EXISTS(SELECT 1 FROM edges WHERE child=?1)",[&id],|r|r.get(0))?;
            if live{return Ok(false);}
            let kind:Option<String>=self.store.db.query_row("SELECT kind FROM records WHERE id=?",[&id],|r|r.get(0)).optional()?;
            if kind.is_none(){return Ok(false);}ensure!(kind.as_deref()==Some("pin-group"),"invalid reclaim kind");
            self.store.db.execute("DELETE FROM edges WHERE parent=?",[&id])?;fault("during_group_reclaim");
            Ok(self.store.db.execute("DELETE FROM records WHERE id=?",[&id])?==1)
        })?;
        Ok(GroupClose{release_ns,reclaim_ns:start.elapsed().as_nanos(),reclaimed})
    }
    pub fn close(mut self)->Result<GroupClose>{self.finish()}
}
impl Drop for PinGroup<'_>{fn drop(&mut self){if self.lease.is_some(){let _=self.finish();}}}
