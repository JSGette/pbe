#[path="../lifetime.rs"] mod lifetime;
#[path="../actions.rs"] mod actions;
use anyhow::{Context,Result,bail};
use sha2::{Digest,Sha256};
use std::io::Write;
use std::path::PathBuf;
fn run()->Result<()> {
    let mut args=std::env::args_os().skip(1);let mut output=None;let mut cas=None;let mut inputs=Vec::new();let mut generation_file=None;let mut generation_id=None;
    while let Some(key)=args.next() {let value=args.next().context("missing option value")?;match key.to_str() {
        Some("--out")=>output=Some(PathBuf::from(value)),Some("--cas-root")=>cas=Some(PathBuf::from(value)),Some("--input")=>inputs.push(PathBuf::from(value)),
        Some("--generation-file")=>generation_file=Some(PathBuf::from(value)),Some("--generation-id")=>generation_id=Some(value.to_str().context("generation encoding")?.parse::<u64>()?),_=>bail!("unknown tool option"),
    }}
    let generation=match (generation_file,generation_id) {(None,None)=>None,(Some(path),Some(id))=>Some(lifetime::GenerationLease::join(&path,id)?),_=>bail!("incomplete tool generation")};
    let flavor=std::env::var("PBE_ACTION_FLAVOR").unwrap_or_default();if flavor=="__fail__" {bail!("requested deterministic action failure");}
    let mut h=Sha256::new();h.update(b"PBE-action-tool/v1\0");h.update((flavor.len() as u64).to_le_bytes());h.update(flavor.as_bytes());
    for path in &inputs {let (digest,size)=actions::digest(path)?;h.update(size.to_le_bytes());h.update(digest.as_bytes());}
    lifetime::pause("action-tool-before-output")?;
    let bytes=format!("{}\n",actions::hex(&h.finalize())).into_bytes();
    let id=match (cas,output) {
        (Some(cas),None)=>actions::publish_bytes(&cas,&bytes)?,
        // The conventional output path is exclusively for the actual Bazel oracle.
        (None,Some(output))=>{let mut file=std::fs::OpenOptions::new().write(true).create_new(true).open(&output)?;file.write_all(&bytes)?;file.sync_all()?;actions::hash(&bytes)},
        _=>bail!("provide exactly one of --cas-root or --out"),
    };
    lifetime::pause("actions-after-output")?;
    actions::emit("tool_finished",serde_json::json!({"inputs":inputs.len(),"generation":generation.as_ref().map(|g|g.id),"output_digest":id}))?;Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
