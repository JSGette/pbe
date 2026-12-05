#[path="../lifetime.rs"] mod lifetime;
#[path="../actions.rs"] mod actions;
use anyhow::{Result,Context,bail,ensure};
use std::path::PathBuf;
fn run()->Result<()> {
    let mut args=std::env::args().skip(1);let mut cas=PathBuf::from(".pbe-cas");let mut op=None;let mut workspace=None;let mut root=None;let mut path=String::new();
    while let Some(key)=args.next(){let value=args.next().context("missing option value")?;match key.as_str(){"--cas"=>cas=PathBuf::from(value),"--op"=>op=Some(value),"--workspace"=>workspace=Some(PathBuf::from(value)),"--root"=>root=Some(value),"--path"=>path=value,_=>bail!("unknown tree option")}}
    let op=op.context("--op required")?;ensure!(if op=="snapshot"{workspace.is_some() && root.is_none() && path.is_empty()}else{workspace.is_none() && root.is_some()},"invalid snapshot/query options");
    std::fs::create_dir_all(cas.join("control"))?;let cas=cas.canonicalize()?;let generation=lifetime::Recovery::open(&cas.join("control/lifetime"))?;
    let mut store=actions::Store::open(&cas,generation.id)?;
    let value=if op=="snapshot"{actions::source_tree::snapshot(&mut store,&workspace.unwrap())?}else{actions::source_tree::View::open(&store,&root.unwrap())?.query(&op,&path)?};
    actions::emit("tree_finished",value)?;Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
