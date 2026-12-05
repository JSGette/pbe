//! Bounded owned-record domain. SQLite/OS/control allocations are separate costs.
use super::{budget::{Budget, Lease}, filegroup, projection, store::{hash, Store}};
use anyhow::{bail, ensure, Context, Result};
use serde::{de::{MapAccess, Visitor}, Deserialize, Deserializer, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fmt, fs::{self, File, OpenOptions}, io::Write, mem::size_of, path::Path, sync::Arc, time::Instant};

trait Heap { fn heap(&self) -> usize; }
impl Heap for String { fn heap(&self) -> usize { self.capacity() } }
impl<T: Heap> Heap for Vec<T> { fn heap(&self) -> usize { self.capacity()*size_of::<T>() + self.iter().map(Heap::heap).sum::<usize>() } }
impl Heap for u8 { fn heap(&self) -> usize { 0 } }
impl Heap for bool { fn heap(&self) -> usize { 0 } }
impl<T: Heap> Heap for Option<T> { fn heap(&self) -> usize { self.as_ref().map_or(0, Heap::heap) } }
impl<A: Heap, B: Heap> Heap for (A,B) { fn heap(&self) -> usize { self.0.heap()+self.1.heap() } }
macro_rules! heap { ($t:ty; $($f:ident),+) => { impl Heap for $t { fn heap(&self)->usize { 0 $(+ self.$f.heap())+ } } }; }

#[derive(Deserialize)]
struct Artifact { path:String, owner:String, source:bool, sha256:String, blob:String, unix_executable:bool }
heap!(Artifact; path,owner,sha256,blob);
#[derive(Deserialize)]
struct Set { order:String, element_type:String, items:Vec<String> }
heap!(Set; order,element_type,items);
#[derive(Deserialize)]
struct Provider { identity:String, files:String, default_runfiles:String, data_runfiles:String, executable:Option<String> }
heap!(Provider; identity,files,default_runfiles,data_runfiles,executable);
#[derive(Deserialize)]
struct Node { label:String, provider:String, definition:String, dependencies:String, configuration:String }
heap!(Node; label,provider,definition,dependencies,configuration);
#[derive(Deserialize)]
struct Rule { name:String, srcs:Vec<String>, data:Vec<String> }
heap!(Rule; name,srcs,data);
#[derive(Deserialize)]
struct Definition { rule:Rule, build:String, runtime:String, prelude:String }
heap!(Definition; rule,build,runtime,prelude);
#[derive(Deserialize)]
struct Configuration { oracle:String, workspace_name:String, source_policy:String, os:String,
    incompatible_filegroup_runfiles_for_data:bool, incompatible_always_include_files_in_data:bool }
heap!(Configuration; oracle,workspace_name,source_policy,os);
struct Pairs(Vec<(String,String)>);
impl Heap for Pairs { fn heap(&self)->usize { self.0.heap() } }
impl<'de> Deserialize<'de> for Pairs {
    fn deserialize<D:Deserializer<'de>>(d:D)->std::result::Result<Self,D::Error> {
        struct Entries;
        impl<'de> Visitor<'de> for Entries {
            type Value=Pairs;
            fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result { f.write_str("source map") }
            fn visit_map<A:MapAccess<'de>>(self,mut map:A)->std::result::Result<Pairs,A::Error> {
                let mut entries=Vec::new(); while let Some(pair)=map.next_entry()? { entries.push(pair); } Ok(Pairs(entries))
            }
        }
        d.deserialize_map(Entries)
    }
}
#[derive(Deserialize)]
struct ContextRecord { schema:String, module:String, configuration:String, sources:Pairs }
heap!(ContextRecord; schema,module,configuration,sources);
heap!(projection::ContextView; schema,module,configuration);
heap!(filegroup::Root; schema,label,node,context);
enum Data { Bytes(Vec<u8>), Artifact(Artifact), Set(Set), Provider(Provider), Node(Node),
    Definition(Definition), Configuration(Configuration), Context(ContextRecord), ProjectedContext(projection::ContextView), Root(filegroup::Root), Dependencies(Vec<String>) }
impl Heap for Data {
    fn heap(&self)->usize { match self {
        Self::Bytes(x)=>x.heap(),Self::Artifact(x)=>x.heap(),Self::Set(x)=>x.heap(),Self::Provider(x)=>x.heap(),
        Self::Node(x)=>x.heap(),Self::Definition(x)=>x.heap(),Self::Configuration(x)=>x.heap(),Self::Context(x)=>x.heap(),
        Self::Root(x)=>x.heap(),Self::Dependencies(x)=>x.heap(),Self::ProjectedContext(x)=>x.heap(),
    } }
}
const KINDS:[&str;11]=["module","configuration","definition","blob","artifact","depset","provider","dependencies","configured-filegroup","context","target"];
fn decode(kind:&str,bytes:Vec<u8>,project:bool)->Result<Data> {
    if project && kind=="context" {return Ok(Data::ProjectedContext(serde_json::from_slice(&bytes)?));}
    if project && kind=="depset" {
        let view:projection::SetView=serde_json::from_slice(&bytes)?;
        return Ok(Data::Set(Set{order:view.order,element_type:view.element_type,items:view.items}));
    }
    Ok(match kind {
        "module"|"blob"=>Data::Bytes(bytes),
        "configuration"=>Data::Configuration(serde_json::from_slice(&bytes)?),
        "definition"=>Data::Definition(serde_json::from_slice(&bytes)?),
        "artifact"=>Data::Artifact(serde_json::from_slice(&bytes)?),
        "depset"=>Data::Set(serde_json::from_slice(&bytes)?),
        "provider"=>Data::Provider(serde_json::from_slice(&bytes)?),
        "dependencies"=>Data::Dependencies(serde_json::from_slice(&bytes)?),
        "configured-filegroup"=>Data::Node(serde_json::from_slice(&bytes)?),
        "context"=>Data::Context(serde_json::from_slice(&bytes)?),
        "target"=>Data::Root(serde_json::from_slice(&bytes)?),
        _=>bail!("unsupported record kind"),
    })
}

// Borrow refs directly from the encoded buffer: no temporary Vec<String>.
fn integrity(id:&str,kind:&str,data:&[u8],refs:&[u8])->Result<()> {
    let count=if refs==b"[]" {0} else {ensure!(refs.len()>=68 && refs[0]==b'[' && (refs.len()-1)%67==0,"noncanonical refs");(refs.len()-1)/67};
    let mut digest=Sha256::new();digest.update(b"PBE/native-slice/record/v1\0");
    digest.update((kind.len() as u64).to_le_bytes());digest.update(kind.as_bytes());
    digest.update((data.len() as u64).to_le_bytes());digest.update(data);digest.update((count as u64).to_le_bytes());
    for i in 0..count {
        let at=1+i*67;let item=&refs[at+1..at+65];
        ensure!(refs[at]==b'"' && refs[at+65]==b'"' && refs[at+66]==if i+1==count {b']'} else {b','},"noncanonical refs");
        ensure!(projection::valid_id(item),"invalid record ID");digest.update(item);
    }
    let mut encoded=String::with_capacity(64);for b in digest.finalize() {use std::fmt::Write;write!(&mut encoded,"{b:02x}")?;}
    ensure!(encoded==id,"record integrity mismatch");Ok(())
}

// Field order is an ownership invariant: decoded allocations die before credit.
// Box storage is freed by the first field's drop, before the lease returns credit.
// Arc<Record> and budget-owner bookkeeping are outside the decoded-data domain.
struct Record { data:Box<Data>, charge:u64, _lease:Lease }
struct Entry { id:[u8;32], record:Arc<Record>, clock:u64 }
#[derive(Default,Serialize,Clone)]
struct Family { loads:u64, encoded_bytes:u64, refs_bytes:u64, decoded_value_bytes:u64, decoded_capacity_bytes:u64, max_decoded_capacity_bytes:u64, projected_source_entries:u64,
    #[cfg(feature="allocation-probe")]
    allocation_probe:ProbeFamily }
#[cfg(feature="allocation-probe")]
#[derive(Default,Serialize,Clone)]
struct ProbeFamily { attempts:u64, failed_decodes:u64, requested_bytes:u64, allocation_calls:u64,
    max_requested_bytes:u64, max_reservation_fraction:f64, min_reservation_slack:Option<u64> }
struct Cache<'a> {
    project:bool,
    store:&'a Store, slots:Vec<Option<Entry>>, _catalog:Lease, budget:Budget, target:u64, clock:u64,
    resident:u64, hits:u64, misses:u64, evictions:u64, payload_reads:u64, families:[Family;11],
}
fn key(id:&str)->Result<[u8;32]> {
    ensure!(id.len()==64,"invalid record ID length");let mut out=[0;32];
    for (i,pair) in id.as_bytes().chunks_exact(2).enumerate() {
        fn digit(b:u8)->Result<u8> {match b {b'0'..=b'9'=>Ok(b-b'0'),b'a'..=b'f'=>Ok(b-b'a'+10),_=>bail!("invalid record ID")}}
        out[i]=(digit(pair[0])?<<4)|digit(pair[1])?;
    }Ok(out)
}
impl<'a> Cache<'a> {
    fn new(store:&'a Store,budget:Budget,target:u64,project:bool)->Result<Self> {
        let charge=(64*size_of::<Option<Entry>>()) as u64;
        let lease=budget.try_acquire(charge)?.context("cache catalog admission denied")?;
        let mut slots=Vec::with_capacity(64);slots.resize_with(64,||None);
        ensure!(slots.capacity()*size_of::<Option<Entry>>()==charge as usize,"unexpected catalog allocation");
        Ok(Self{project,store,slots,_catalog:lease,budget,target,clock:0,resident:0,hits:0,misses:0,evictions:0,payload_reads:0,families:std::array::from_fn(|_|Family::default())})
    }
    fn evict(&mut self)->bool {
        let victim=self.slots.iter().enumerate().filter_map(|(i,e)|e.as_ref().filter(|e|Arc::strong_count(&e.record)==1).map(|e|(i,e.clock))).min_by_key(|x|x.1);
        if let Some((i,_))=victim {let entry=self.slots[i].take().unwrap();self.resident-=entry.record.charge;drop(entry);self.evictions+=1;true}else{false}
    }
    fn get(&mut self,id:&str)->Result<Arc<Record>> {
        let key=key(id)?;self.clock+=1;
        for entry in self.slots.iter_mut().flatten() {if entry.id==key {entry.clock=self.clock;self.hits+=1;return Ok(entry.record.clone());}}
        self.misses+=1;
        // Only integer lengths/kind are read before admission, not BLOB payloads.
        let (kind,data_len,refs_len):(String,i64,i64)=self.store.db.query_row("SELECT kind,length(data),length(refs) FROM records WHERE id=?",[id],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?)))?;
        let family=KINDS.iter().position(|k|*k==kind).context("unsupported record kind")?;
        let data_len=u64::try_from(data_len)?;let refs_len=u64::try_from(refs_len)?;
        // Conservative model for finite typed strings/vectors plus serde scratch.
        // Raw byte payloads do not get the JSON expansion factor.
        let (factor,ref_factor)=match (self.project,kind.as_str()) {
            (true,"context")=>(6,2), (true,"depset")=>(8,2),
            (_,"blob"|"module")=>(1,4),_=>(64,4),
        };
        let reserve=data_len.checked_mul(factor).and_then(|n|refs_len.checked_mul(ref_factor).and_then(|r|n.checked_add(r))).and_then(|n|n.checked_add(4096)).context("record reservation overflow")?;
        let lease=loop {match self.budget.try_acquire(reserve)? {Some(lease)=>break lease,None=>ensure!(self.evict(),"record admission denied: live handles occupy budget")}};
        self.payload_reads+=1;self.store.reads.set(self.store.reads.get()+1);
        #[cfg(feature="allocation-probe")]
        let probe=super::allocation_probe::Scope::begin().context("nested allocation probe")?;
        let decoded=(||->Result<Box<Data>> {
            let (bytes,refs):(Vec<u8>,Vec<u8>)=self.store.db.query_row("SELECT data,refs FROM records WHERE id=?",[id],|r|Ok((r.get(0)?,r.get(1)?)))?;
            ensure!(bytes.len() as u64==data_len && refs.len() as u64==refs_len,"immutable record changed during admission");
            integrity(id,&kind,&bytes,&refs)?;
            let data=Box::new(decode(&kind,bytes,self.project)?);
            drop(refs); // all serde scratch and encoded staging die before shrink
            Ok(data)
        })();
        #[cfg(feature="allocation-probe")]
        {
            let traffic=probe.finish();let observed=&mut self.families[family].allocation_probe;
            observed.attempts+=1;observed.failed_decodes+=u64::from(decoded.is_err());
            observed.requested_bytes+=traffic.bytes;observed.allocation_calls+=traffic.calls;
            observed.max_requested_bytes=observed.max_requested_bytes.max(traffic.bytes);
            observed.max_reservation_fraction=observed.max_reservation_fraction.max(traffic.bytes as f64/reserve as f64);
            let slack=reserve.saturating_sub(traffic.bytes);
            observed.min_reservation_slack=Some(observed.min_reservation_slack.map_or(slack,|old|old.min(slack)));
            ensure!(!traffic.overflow && traffic.bytes<=reserve,"observed allocation traffic exceeds reservation: requested={} reserve={reserve}",traffic.bytes);
        }
        let data=decoded?;
        let charge=(size_of::<Data>()+data.heap()) as u64;
        ensure!(charge<=reserve,"decoded capacity exceeds reservation model");
        lease.shrink(charge)?;
        // The staging owner closes now; child-held record memory keeps its root
        // credit until the last cache/consumer Arc releases the decoded value.
        let downstream=lease.sub_budget(charge)?;
        let payload_lease=downstream.try_acquire(charge)?.context("reserved child admission failed")?;
        let decoded_value_bytes=(size_of::<Data>()+data.heap()) as u64;
        let record=Arc::new(Record{data,charge,_lease:payload_lease});drop(lease);
        let family=&mut self.families[family];family.loads+=1;family.encoded_bytes+=data_len;family.refs_bytes+=refs_len;
        if let Data::ProjectedContext(context)=record.data.as_ref() {family.projected_source_entries+=context.sources.0 as u64;}
        family.decoded_value_bytes+=decoded_value_bytes;
        family.decoded_capacity_bytes+=charge;family.max_decoded_capacity_bytes=family.max_decoded_capacity_bytes.max(charge);
        while self.resident+charge>self.target {if !self.evict() {break;}}
        if !self.slots.iter().any(Option::is_none) {self.evict();}
        if let Some(slot)=self.slots.iter_mut().find(|e|e.is_none()) {*slot=Some(Entry{id:key,record:record.clone(),clock:self.clock});self.resident+=charge;}
        Ok(record)
    }
    fn metrics(&self)->Value {
        let families:serde_json::Map<String,Value>=KINDS.iter().zip(&self.families).map(|(k,v)|(k.to_string(),serde_json::to_value(v).unwrap())).collect();
        json!({"hits":self.hits,"misses":self.misses,"evictions":self.evictions,"payload_reads":self.payload_reads,
            "cache_resident_charge":self.resident,"resident_target":self.target,"families":families,"budget":self.budget.snapshot(),
            "allocation_probe_enabled":cfg!(feature="allocation-probe"),
            "project_records":self.project,
            "scope":"owned Box<Data> + String/Vec capacity + staging reservation + fixed cache slots; excludes Arc/lease bookkeeping, SQLite/OS/control/diagnostics/path allocations"})
    }
}
macro_rules! typed { ($r:expr,$v:ident) => {match $r.data.as_ref() {Data::$v(value)=>value,_=>bail!("record type mismatch")}}; }

#[derive(Serialize)]
struct Visible<'a> { path:&'a str, owner:&'a str, source:bool }
fn visible(a:&Artifact)->Visible<'_> {Visible{path:&a.path,owner:&a.owner,source:a.source}}
fn write_artifact(out:&Path,field:&str,a:&Artifact,bytes:&[u8])->Result<()> {
    filegroup::logical(&a.path)?;
    let base=out.join(field);let base=if field=="files" {base}else{base.join("_main")};let path=base.join(&a.path);
    fs::create_dir_all(path.parent().unwrap())?;let mut file=OpenOptions::new().write(true).create_new(true).open(path)?;
    file.write_all(bytes)?;file.sync_all()?;
    #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;file.set_permissions(fs::Permissions::from_mode(if a.unix_executable {0o755}else{0o644}))?;}
    #[cfg(not(unix))] let _=a.unix_executable;
    Ok(())
}

pub fn consume(store:&Store,root_id:&str,out:&Path,limit:u64,target:u64,hold_decoded:bool,project:bool)->Result<Value> {
    consume_in_domain(store,root_id,out,Budget::new(limit)?,target,hold_decoded,project)
}
pub fn consume_in_domain(store:&Store,root_id:&str,out:&Path,budget:Budget,target:u64,hold_decoded:bool,project:bool)->Result<Value> {
    let start=Instant::now();
    let mut cache=Cache::new(store,budget.clone(),target,project)?;
    let operation=(||->Result<Value>{
        let root_record=cache.get(root_id)?;let root=typed!(root_record,Root);ensure!(root.schema=="filegroup-root/v1","unsupported root schema");
        let node_record=cache.get(&root.node)?;let node=typed!(node_record,Node);ensure!(node.label==root.label,"label mismatch");
        {
            let context_record=cache.get(&root.context)?;
            let (schema,configuration,module)=match context_record.data.as_ref() {
                Data::Context(c)=>(&c.schema,&c.configuration,&c.module),
                Data::ProjectedContext(c)=>(&c.schema,&c.configuration,&c.module),
                _=>bail!("record type mismatch"),
            };
            ensure!(schema=="sealed-source/v1" && *configuration==node.configuration,"context mismatch");
            let definition_record=cache.get(&node.definition)?;let definition=typed!(definition_record,Definition);
            ensure!(definition.build==*module && definition.runtime==hash(include_str!("filegroup.rs").as_bytes()),"definition version mismatch");
            let module=cache.get(&definition.build)?;let _=typed!(module,Bytes);
            let configuration_record=cache.get(&node.configuration)?;let configuration=typed!(configuration_record,Configuration);
            ensure!(configuration.oracle=="9.3.3" && configuration.workspace_name=="_main" && configuration.incompatible_filegroup_runfiles_for_data && configuration.incompatible_always_include_files_in_data,"unsupported configuration");
        }
        let provider_record=cache.get(&node.provider)?;let provider=typed!(provider_record,Provider);
        ensure!(provider.identity=="bazel9.3.3/DefaultInfo/native-filegroup/v1","provider identity mismatch");
        fs::create_dir(out)?;let mut manifest=File::create(out.join("provider.json"))?;
        manifest.write_all(b"{\"label\":")?;serde_json::to_writer(&mut manifest,&root.label)?;
        manifest.write_all(b",\"workspace_name\":\"_main\"")?;
        let mut materialized=0;
        for (field,id) in [("files",&provider.files),("default_runfiles",&provider.default_runfiles),("data_runfiles",&provider.data_runfiles)] {
            let set_record=cache.get(id)?;let set=typed!(set_record,Set);
            ensure!(set.order=="default" && set.element_type=="Artifact","unsupported depset");
            write!(&mut manifest,",\"{field}\":[")?;
            for (i,id) in set.items.iter().enumerate() {
                let artifact_record=cache.get(id)?;let artifact=typed!(artifact_record,Artifact);
                ensure!(artifact.source && artifact.owner==format!("//:{}",artifact.path),"unsupported artifact");
                let blob_record=cache.get(&artifact.blob)?;let bytes=typed!(blob_record,Bytes);
                ensure!(hash(bytes)==artifact.sha256,"artifact digest mismatch");
                if hold_decoded && materialized==0 {
                    println!("{}",json!({"event":"decoded_held","budget":budget.snapshot()}));std::io::stdout().flush()?;
                    let mut line=String::new();std::io::stdin().read_line(&mut line)?;
                }
                if i!=0 {manifest.write_all(b",")?;}serde_json::to_writer(&mut manifest,&visible(artifact))?;
                write_artifact(out,field,artifact,bytes)?;materialized+=1;
            }manifest.write_all(b"]")?;
        }
        manifest.write_all(b",\"executable\":")?;
        if let Some(id)=&provider.executable {let record=cache.get(id)?;serde_json::to_writer(&mut manifest,&visible(typed!(record,Artifact)))?;}else{manifest.write_all(b"null")?;}
        manifest.write_all(b"}")?;manifest.sync_all()?;
        Ok(json!({"materialized_files":materialized,"source_reads":filegroup::source_attempts()}))
    })();
    let mut metrics=cache.metrics();drop(cache);metrics["after_drop"]=serde_json::to_value(budget.snapshot())?;
    ensure!(budget.snapshot().used==0,"record-domain credit leak");
    match operation {Ok(mut value)=>{value["accounting"]=metrics;value["consume_ns"]=json!(start.elapsed().as_nanos());Ok(value)},Err(error)=>Err(error.context(format!("accounted_consumer_cleanup={metrics}")))}
}

pub fn census(store:&Store,limit:u64,target:u64,project:bool)->Result<Value> {
    census_in_domain(store,Budget::new(limit)?,target,project)
}
pub fn census_in_domain(store:&Store,budget:Budget,target:u64,project:bool)->Result<Value> {
    let mut cache=Cache::new(store,budget.clone(),target,project)?;let mut cursor=String::new();let mut count=0;
    let operation=(||->Result<()> {loop {
        use rusqlite::OptionalExtension;
        let id:Option<String>=store.db.query_row("SELECT id FROM records WHERE id>? ORDER BY id LIMIT 1",[&cursor],|r|r.get(0)).optional()?;
        let Some(id)=id else{break};let record=cache.get(&id)?;drop(record);cursor=id;count+=1;
    }Ok(())})();
    let mut metrics=cache.metrics();drop(cache);metrics["after_drop"]=serde_json::to_value(budget.snapshot())?;metrics["unique_records"]=json!(count);
    ensure!(budget.snapshot().used==0,"record-domain credit leak");
    match operation {Ok(())=>Ok(metrics),Err(error)=>Err(error.context(format!("accounted_census_cleanup={metrics}")))}
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn counted_vectors_include_capacity_not_only_length() {
        let mut values=Vec::with_capacity(32);values.push(String::from("abc"));
        assert_eq!(values.heap(),32*size_of::<String>()+3);
    }
    #[test]
    fn borrowed_ref_integrity_matches_store_and_rejects_changes() {
        let refs=vec!["a".repeat(64),"b".repeat(64)];let data=b"payload";
        let id=super::super::store::identity("blob",data,&refs);let encoded=serde_json::to_vec(&refs).unwrap();
        integrity(&id,"blob",data,&encoded).unwrap();assert!(integrity(&id,"blob",b"changed",&encoded).is_err());
    }
    #[test]
    fn canonical_refs_reject_whitespace_escapes_and_invalid_delimiters() {
        let refs=vec!["a".repeat(64),"b".repeat(64)];let data=b"payload";
        let id=super::super::store::identity("blob",data,&refs);let encoded=serde_json::to_vec(&refs).unwrap();
        for at in [0,1,65,66,67,68,132,133,134] {
            let mut bad=encoded.clone();bad[at]=b' ';assert!(integrity(&id,"blob",data,&bad).is_err());
        }
        let escaped=format!("[\"{}\",\"{}\"]","\\u0061".repeat(64),"b".repeat(64));
        assert!(integrity(&id,"blob",data,escaped.as_bytes()).is_err());
        assert!(integrity(&id,"blob",data,b"[] ").is_err());
    }
}
