//! Finite native.filegroup compatibility, informed by pinned Bazel Filegroup.java
//! and Runfiles.java (Apache-2.0). No Java object or historical cache is retained.
use super::store::{hash, fault, Store};
use anyhow::{ensure, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use starlark::environment::{Globals, Module};
use starlark::eval::Evaluator;
use starlark::syntax::{AstModule,Dialect};
use std::collections::{BTreeMap,BTreeSet};
use std::fs::{self,OpenOptions};
use std::io::Write;
use std::path::Path;
use std::time::Instant;
use std::sync::atomic::{AtomicBool,AtomicU64,Ordering};

static SOURCE_ALLOWED:AtomicBool=AtomicBool::new(false);
static SOURCE_ATTEMPTS:AtomicU64=AtomicU64::new(0);
pub fn enable_source_ingest() { SOURCE_ALLOWED.store(true,Ordering::Relaxed); }
pub fn source_attempts()->u64 { SOURCE_ATTEMPTS.load(Ordering::Relaxed) }
fn source_access()->Result<()> {
    SOURCE_ATTEMPTS.fetch_add(1,Ordering::Relaxed);
    ensure!(SOURCE_ALLOWED.load(Ordering::Relaxed),"source access forbidden in consumer");Ok(())
}
fn source_bytes(path:&Path)->Result<Vec<u8>> {source_access()?;Ok(fs::read(path)?)}
fn source_metadata(path:&Path,follow:bool)->Result<fs::Metadata> {source_access()?;Ok(if follow{fs::metadata(path)?}else{fs::symlink_metadata(path)?})}

const PRELUDE:&str="_pbe_rules = []\ndef filegroup(**attrs):\n    srcs = attrs.get(\"srcs\", [])\n    data = attrs.get(\"data\", [])\n    if type(srcs) != \"list\" or type(data) != \"list\":\n        fail(\"slice requires list-valued srcs/data\")\n    attrs[\"srcs\"] = list(srcs)\n    attrs[\"data\"] = list(data)\n    _pbe_rules.append(attrs)\n";
#[derive(Clone,Deserialize,Serialize)]
#[serde(deny_unknown_fields)]
struct Rule { name:String,srcs:Vec<String>,data:Vec<String> }
#[derive(Clone,Deserialize,Serialize)]
pub struct Artifact { pub path:String,pub owner:String,pub source:bool,pub blob:String,pub sha256:String,pub unix_executable:bool }
#[derive(Deserialize,Serialize)]
struct Depset { order:String,element_type:String,items:Vec<String> }
#[derive(Deserialize,Serialize)]
struct Provider { identity:String,files:String,default_runfiles:String,data_runfiles:String,executable:Option<String> }
#[derive(Deserialize,Serialize)]
struct Node { label:String,provider:String,definition:String,dependencies:String,configuration:String }
#[derive(Deserialize,Serialize)]
pub struct Root { pub schema:String,pub label:String,pub node:String,pub context:String }
#[derive(Clone)]
struct Built { node:String, files:Vec<String>,default:Vec<String>,data:Vec<String> }

pub fn logical(path:&str)->Result<()> {
    ensure!(!path.is_empty() && path.split('/').all(|c|!c.is_empty() && c!="." && c!=".." && !c.ends_with(['.',' '])),"invalid logical path");
    ensure!(!path.chars().any(|c|"\\:\0<>\"|?*".contains(c)),"unsupported path character");
    for part in path.split('/') {
        let name=part.split('.').next().unwrap().to_ascii_uppercase();
        ensure!(!["CON","PRN","AUX","NUL"].contains(&name.as_str()) && !(name.len()==4 && (name.starts_with("COM")||name.starts_with("LPT")) && matches!(name.as_bytes()[3],b'1'..=b'9')),"reserved path");
    }
    Ok(())
}
fn name(label:&str)->Result<String> {
    let s=label.strip_prefix("//:").or_else(||label.strip_prefix(':')).unwrap_or(label);
    logical(s)?;Ok(s.into())
}
fn unique(parts:impl IntoIterator<Item=String>)->Vec<String> {
    let mut seen=BTreeSet::new();parts.into_iter().filter(|x|seen.insert(x.clone())).collect()
}
fn definitions(source:&str)->Result<BTreeMap<String,Rule>> {
    ensure!(!source.contains("_pbe_") && !source.contains("def filegroup"),"reserved adapter namespace");
    let ast=AstModule::parse("BUILD.bazel",format!("{PRELUDE}\n{source}\n_pbe_rules\n"),&Dialect::Standard).map_err(|e|anyhow::anyhow!(e.to_string()))?;
    let values:Result<Value>=Module::with_temp_heap(|module| {
        let mut evaluator=Evaluator::new(&module);
        let value=evaluator.eval_module(ast,&Globals::standard()).map_err(|e|anyhow::anyhow!(e.to_string()))?;
        Ok(value.to_json_value()?)
    });
    let rows:Vec<Rule>=serde_json::from_value(values?)?;ensure!(rows.len()<=10_000,"slice rule limit exceeded");
    let mut result=BTreeMap::new();
    for rule in rows {logical(&rule.name)?;ensure!(result.insert(rule.name.clone(),rule).is_none(),"duplicate target declaration");}
    Ok(result)
}

struct Builder<'a> {
    store:&'a Store, workspace:&'a Path, definitions:BTreeMap<String,Rule>,memo:BTreeMap<String,Built>,visiting:BTreeSet<String>,
    sources:BTreeMap<String,String>,case_keys:BTreeSet<String>,source_bytes:u64,source_reads:u64,build_id:String,config:String
}
impl Builder<'_> {
    fn source(&mut self,path:&str)->Result<Built> {
        ensure!(self.sources.len()<10_000,"slice source count limit exceeded");
        ensure!(self.case_keys.insert(path.to_lowercase()),"case-aliased source path rejected");
        let mut physical=self.workspace.to_path_buf();
        for component in path.split('/') {physical.push(component);ensure!(!source_metadata(&physical,false)?.file_type().is_symlink(),"symlink source rejected");}
        let before=source_metadata(&physical,true)?;ensure!(before.is_file() && before.len()<=16*1024*1024,"source not regular or too large");
        let bytes=source_bytes(&physical)?;self.source_reads+=1;self.source_bytes+=bytes.len() as u64;
        ensure!(self.source_bytes<=64*1024*1024,"slice total source byte limit exceeded");
        let after=source_metadata(&physical,true)?;ensure!(before.len()==after.len() && before.modified()?==after.modified()? && bytes.len() as u64==after.len(),"source changed during ingest");
        #[cfg(unix)] let executable={use std::os::unix::fs::PermissionsExt;before.permissions().mode()&0o111!=0};
        #[cfg(not(unix))] let executable=false;
        let blob=self.store.put("blob",&bytes,&[])?;
        let artifact=Artifact{path:path.into(),owner:format!("//:{path}"),source:true,sha256:hash(&bytes),blob:blob.clone(),unix_executable:executable};
        let id=self.store.json("artifact",&artifact,&[blob])?;self.sources.insert(path.into(),id.clone());
        Ok(Built{node:id.clone(),files:vec![id.clone()],default:vec![],data:vec![id]})
    }
    fn depset(&self,items:&[String])->Result<String> {self.store.json("depset",&Depset{order:"default".into(),element_type:"Artifact".into(),items:items.into()},items)}
    fn eval(&mut self,label:&str,depth:usize)->Result<Built> {
        ensure!(depth<=128,"slice dependency depth limit exceeded");let name=name(label)?;
        if let Some(value)=self.memo.get(&name) {return Ok(value.clone());}
        ensure!(self.visiting.insert(name.clone()),"dependency cycle at {name}");
        let result=if let Some(rule)=self.definitions.get(&name).cloned() {
            let mut srcs=Vec::new();for label in &rule.srcs {srcs.push(self.eval(label,depth+1)?);}
            let mut data=Vec::new();for label in &rule.data {data.push(self.eval(label,depth+1)?);}
            let files=unique(srcs.iter().flat_map(|x|x.files.clone()));
            // Pinned Bazel flags both true. Data deps contribute files + data runfiles;
            // source-rule deps contribute their default or data runfiles respectively.
            let data_deps=unique(data.iter().flat_map(|x|x.files.iter().chain(&x.data).cloned()));
            let default=unique(data_deps.iter().cloned().chain(srcs.iter().flat_map(|x|x.default.clone())));
            let run_data=unique(files.iter().cloned().chain(data_deps).chain(srcs.iter().flat_map(|x|x.data.clone())));
            let provider=Provider{identity:"bazel9.3.3/DefaultInfo/native-filegroup/v1".into(),files:self.depset(&files)?,default_runfiles:self.depset(&default)?,data_runfiles:self.depset(&run_data)?,executable:if files.len()==1 {Some(files[0].clone())} else {None}};
            let mut refs=vec![provider.files.clone(),provider.default_runfiles.clone(),provider.data_runfiles.clone()];refs.extend(provider.executable.clone());
            let provider_id=self.store.json("provider",&provider,&refs)?;
            let definition=self.store.json("definition",&json!({"rule":rule,"build":self.build_id,"runtime":hash(include_str!("filegroup.rs").as_bytes()),"prelude":PRELUDE}),&[self.build_id.clone()])?;
            let dep_ids:Vec<String>=srcs.iter().chain(&data).map(|x|x.node.clone()).collect();
            let dependencies=self.store.json("dependencies",&dep_ids,&dep_ids)?;
            let node=Node{label:format!("//:{name}"),provider:provider_id.clone(),definition:definition.clone(),dependencies:dependencies.clone(),configuration:self.config.clone()};
            let id=self.store.json("configured-filegroup",&node,&[provider_id,definition,dependencies,self.config.clone()])?;
            Built{node:id,files,default,data:run_data}
        } else {self.source(&name).with_context(||format!("unresolved source/target {name}"))?};
        self.visiting.remove(&name);self.memo.insert(name,result.clone());Ok(result)
    }
}

pub fn produce(store:&Store,workspace:&Path,targets:&[String])->Result<Value> {
    let start=Instant::now();let physical=workspace.join("BUILD.bazel");
    ensure!(!source_metadata(&physical,false)?.file_type().is_symlink(),"symlink BUILD rejected");
    let source=String::from_utf8(source_bytes(&physical)?)?;ensure!(source.len()<=2*1024*1024,"BUILD too large");
    let evaluated=Instant::now();let defs=definitions(&source)?;let starlark_ns=evaluated.elapsed().as_nanos();
    let result=store.transaction(||{
        let build_id=store.put("module",source.as_bytes(),&[])?;
        let config=store.json("configuration",&json!({"oracle":"9.3.3","workspace_name":"_main","incompatible_filegroup_runfiles_for_data":true,"incompatible_always_include_files_in_data":true,"source_policy":"cooperating-regular-files/v1","os":std::env::consts::OS}),&[])?;
        let mut builder=Builder{store,workspace,definitions:defs,memo:BTreeMap::new(),visiting:BTreeSet::new(),sources:BTreeMap::new(),case_keys:BTreeSet::new(),source_bytes:0,source_reads:1,build_id:build_id.clone(),config:config.clone()};
        let mut built=BTreeMap::new();
        for target in targets {let n=name(target)?;ensure!(builder.definitions.contains_key(&n),"requested target is not declared filegroup");built.insert(format!("//:{n}"),builder.eval(&n,0)?);}
        let mut refs=vec![build_id.clone(),config.clone()];refs.extend(builder.sources.values().cloned());
        let context=store.json("context",&json!({"schema":"sealed-source/v1","module":build_id,"configuration":config,"sources":builder.sources}),&refs)?;
        let mut roots=BTreeMap::new();
        for (label,built) in built {
            let root=Root{schema:"filegroup-root/v1".into(),label:label.clone(),node:built.node.clone(),context:context.clone()};
            let root_id=store.json("target",&root,&[built.node,context.clone()])?;
            store.bind(&context,&label,&root_id)?;roots.insert(label,root_id);
        }
        fault("before_commit");
        Ok(json!({"context":context,"roots":roots,"source_reads":builder.source_reads,"source_bytes":builder.source_bytes,"starlark_ns":starlark_ns}))
    })?;
    fault("after_commit");let mut result=result;result["producer_ns"]=json!(start.elapsed().as_nanos());result["counts"]=store.counts()?;Ok(result)
}

fn visible(a:&Artifact)->Value {json!({"path":a.path,"owner":a.owner,"source":a.source})}
fn materialize(base:&Path,relative:&str,bytes:&[u8],executable:bool)->Result<()> {
    logical(relative)?;let path=base.join(relative);fs::create_dir_all(path.parent().unwrap())?;
    let mut file=OpenOptions::new().write(true).create_new(true).open(&path)?;file.write_all(bytes)?;file.sync_all()?;
    #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;file.set_permissions(fs::Permissions::from_mode(if executable {0o755}else{0o644}))?;}
    #[cfg(not(unix))] let _=executable;
    Ok(())
}
pub fn consume(store:&Store,root:&Root,out:Option<&Path>)->Result<Value> {
    let start=Instant::now();let before=store.reads.get();
    ensure!(root.schema=="filegroup-root/v1","unsupported root schema");
    let node:Node=store.decode(&root.node,"configured-filegroup")?;ensure!(node.label==root.label,"label mismatch");
    let context:Value=store.decode(&root.context,"context")?;ensure!(context["schema"]=="sealed-source/v1","unsupported context");
    let definition:Value=store.decode(&node.definition,"definition")?;
    let module=definition["build"].as_str().context("missing definition module")?;store.get(module,"module")?;
    ensure!(definition["runtime"]==hash(include_str!("filegroup.rs").as_bytes()),"native definition version mismatch");
    let config:Value=store.decode(&node.configuration,"configuration")?;
    ensure!(config["workspace_name"]=="_main" && config["incompatible_filegroup_runfiles_for_data"]==true && config["incompatible_always_include_files_in_data"]==true,"unsupported configuration");
    let provider:Provider=store.decode(&node.provider,"provider")?;
    ensure!(provider.identity=="bazel9.3.3/DefaultInfo/native-filegroup/v1","provider identity mismatch");
    let mut public=serde_json::Map::new();public.insert("label".into(),json!(node.label));public.insert("workspace_name".into(),json!("_main"));
    let mut artifacts:BTreeMap<String,Artifact>=BTreeMap::new();let mut blobs:BTreeMap<String,Vec<u8>>=BTreeMap::new();let mut outputs=Vec::new();
    for (field,id) in [("files",&provider.files),("default_runfiles",&provider.default_runfiles),("data_runfiles",&provider.data_runfiles)] {
        let set:Depset=store.decode(id,"depset")?;ensure!(set.order=="default" && set.element_type=="Artifact","unsupported depset shape");
        let mut seen=BTreeSet::new();let mut values=Vec::new();
        for id in set.items {
            ensure!(seen.insert(id.clone()),"duplicate sealed depset element");
            if !artifacts.contains_key(&id) {
                let artifact:Artifact=store.decode(&id,"artifact")?;logical(&artifact.path)?;
                ensure!(artifact.source && artifact.owner==format!("//:{}",artifact.path),"unsupported artifact owner/kind");
                let blob=store.get(&artifact.blob,"blob")?;ensure!(hash(&blob)==artifact.sha256,"artifact digest mismatch");
                blobs.insert(id.clone(),blob);artifacts.insert(id.clone(),artifact);
            }
            let a=&artifacts[&id];values.push(visible(a));
            let relative=if field=="files" {format!("files/{}",a.path)} else {format!("{field}/_main/{}",a.path)};
            outputs.push((relative,id));
        }
        public.insert(field.into(),json!(values));
    }
    public.insert("executable".into(),match &provider.executable {Some(id)=>visible(artifacts.get(id).context("executable outside closure")?),None=>Value::Null});
    let hydrate_ns=start.elapsed().as_nanos();let materialize_start=Instant::now();
    if let Some(out)=out {fs::create_dir(out)?;for (relative,id) in &outputs {materialize(out,relative,&blobs[id],artifacts[id].unix_executable)?;}}
    let digests:BTreeMap<String,String>=artifacts.values().map(|a|(a.path.clone(),a.sha256.clone())).collect();
    Ok(json!({"provider":public,"digests":digests,"hydration_record_reads":store.reads.get()-before,"hydration_ns":hydrate_ns,"materialization_ns":materialize_start.elapsed().as_nanos(),"source_reads":source_attempts(),"artifact_count":artifacts.len(),"materialized_files":if out.is_some(){outputs.len()}else{0}}))
}

#[cfg(test)]
mod tests {
    #[test]
    fn consumer_source_gate_rejects_before_filesystem_access() {
        let error=super::source_bytes(std::path::Path::new("this-source-is-intentionally-unavailable")).unwrap_err();
        assert!(error.to_string().contains("source access forbidden"));
        assert_eq!(super::source_attempts(),1);
    }
}
