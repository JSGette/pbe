//! Comparison-only delivery helper for a real Bazel exported DefaultInfo.
#[path="../slice/mod.rs"] mod slice;
use anyhow::{Context,Result,ensure};
use serde::{Deserialize,Serialize};
use std::{collections::BTreeMap,fs::{self,File,OpenOptions},io::Write,path::Path};
#[derive(Deserialize,Serialize)]
struct Artifact {path:String,owner:String,source:bool}
#[derive(Deserialize,Serialize)]
struct Provider {label:String,workspace_name:String,files:Vec<Artifact>,default_runfiles:Vec<Artifact>,data_runfiles:Vec<Artifact>,executable:Option<Artifact>}
fn run()->Result<()> {
    let mut args=std::env::args().skip(1);let mut opts=BTreeMap::new();
    while let Some(key)=args.next(){opts.insert(key,args.next().context("missing option value")?);}
    let root=Path::new(opts.get("--workspace").context("--workspace required")?);
    let out=Path::new(opts.get("--out").context("--out required")?);
    let provider:Provider=serde_json::from_slice(&fs::read(opts.get("--provider").context("--provider required")?)?)?;
    let hashes:BTreeMap<String,String>=serde_json::from_slice(&fs::read(opts.get("--hashes").context("--hashes required")?)?)?;
    ensure!(provider.workspace_name=="_main","unsupported workspace");fs::create_dir(out)?;
    let mut manifest=File::create(out.join("provider.json"))?;serde_json::to_writer(&mut manifest,&provider)?;manifest.sync_all()?;
    let mut count=0;
    for (field,artifacts) in [("files",&provider.files),("default_runfiles",&provider.default_runfiles),("data_runfiles",&provider.data_runfiles)] {
        for artifact in artifacts {
            slice::filegroup::logical(&artifact.path)?;ensure!(artifact.source && artifact.owner==format!("//:{}",artifact.path),"unsupported artifact");
            let source=root.join(&artifact.path);let bytes=fs::read(&source)?;
            ensure!(hashes.get(&artifact.path)==Some(&slice::store::hash(&bytes)),"source digest mismatch");
            let base=out.join(field);let base=if field=="files" {base}else{base.join("_main")};let path=base.join(&artifact.path);
            fs::create_dir_all(path.parent().unwrap())?;let mut file=OpenOptions::new().write(true).create_new(true).open(path)?;
            file.write_all(&bytes)?;file.sync_all()?;
            #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;let executable=fs::metadata(source)?.permissions().mode()&0o111!=0;file.set_permissions(fs::Permissions::from_mode(if executable {0o755}else{0o644}))?;}
            count+=1;
        }
    }
    println!("{}",serde_json::json!({"command":"materialize","materialized_files":count}));Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
