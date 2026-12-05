#[path="../lifetime.rs"] mod lifetime;
#[path="../actions.rs"] mod actions;
use anyhow::{Context,Result,bail,ensure};
use std::path::PathBuf;
fn run()->Result<()> {
    let mut args=std::env::args_os().skip(1);let mut cas=None;let mut plan=None;let mut workspace=None;let mut tool=None;let mut context=None;let mut source_root=None;let mut jobs=2;let mut timeout=30000;
    while let Some(key)=args.next() {let value=args.next().context("missing option value")?;match key.to_str() {
        Some("--cas")=>cas=Some(PathBuf::from(value)),Some("--plan")=>plan=Some(PathBuf::from(value)),Some("--workspace")=>workspace=Some(PathBuf::from(value)),Some("--tool")=>tool=Some(PathBuf::from(value)),
        Some("--source-root")=>source_root=Some(value.into_string().map_err(|_|anyhow::anyhow!("source root encoding"))?),
        Some("--context")=>context=Some(value.into_string().map_err(|_|anyhow::anyhow!("context encoding"))?),Some("--jobs")=>jobs=value.to_str().context("jobs encoding")?.parse()?,Some("--timeout-ms")=>timeout=value.to_str().context("timeout encoding")?.parse::<u64>()?,_=>bail!("unknown option"),
    }}
    ensure!((1..=8).contains(&jobs) && timeout>0,"invalid jobs/timeout");
    ensure!((context.is_some() && plan.is_none() && workspace.is_none() && tool.is_none() && source_root.is_none()) || (context.is_none() && plan.is_some() && tool.is_some() && (workspace.is_some() != source_root.is_some())),"provide --context or --plan/--tool with exactly one of --workspace/--source-root");
    // CAS and local AC always exist; location is the only storage mode option.
    let cas=cas.unwrap_or_else(||PathBuf::from(".pbe-cas"));std::fs::create_dir_all(cas.join("control"))?;let cas=cas.canonicalize()?;
    let generation=lifetime::Recovery::open(&cas.join("control/lifetime"))?;let containment=lifetime::Containment::new()?;
    let mut store=actions::Store::open(&cas,generation.id)?;
    let (context,sealed)=if let Some(context)=context {(context.clone(),store.load(&context)?)}else if let Some(root)=source_root {store.seal_tree(&root,plan.unwrap().to_str().context("plan path encoding")?,tool.unwrap().to_str().context("tool path encoding")?)?}else{store.seal(&plan.unwrap(),&workspace.unwrap(),&tool.unwrap())?};
    let result=actions::execute(&mut store,&sealed,&context,&generation,&containment,jobs,std::time::Duration::from_millis(timeout))?;
    containment.finish()?;actions::emit("finished",result)?;Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
