#[path="../slice/mod.rs"] mod slice;
#[path="../lifetime.rs"] mod lifetime;
use anyhow::{bail,Context,Result};
use serde_json::{json,Value};
use std::collections::BTreeMap;
use std::io::{self,Write};
use std::path::Path;
use std::time::Instant;
use slice::{accounted,filegroup,store::Store};

fn emit(value:&Value)->Result<()> {println!("{value}");io::stdout().flush()?;Ok(())}
fn ack()->Result<()> {let mut s=String::new();io::stdin().read_line(&mut s)?;Ok(())}
fn run()->Result<()> {
    let total=Instant::now();let mut args=std::env::args().skip(1);let command=args.next().context("command required")?;
    let mut options=BTreeMap::new();let mut flags=Vec::new();
    while let Some(arg)=args.next() {if ["--ack","--hold","--hold-decoded","--project-records"].contains(&arg.as_str()) {flags.push(arg);} else {options.insert(arg,args.next().context("option value required")?);}}
    let generation=match (options.get("--generation-file"),options.get("--generation-id")) {
        (None,None)=>None,
        (Some(path),Some(id))=>{
            anyhow::ensure!(["consume-bounded","census"].contains(&command.as_str()),"generation requires a bounded command");
            Some(lifetime::GenerationLease::join(Path::new(path),id.parse()?)?)
        },
        _=>bail!("generation file and id must be supplied together"),
    };
    let shared=match (options.get("--common-memory-budget"),options.get("--sqlite-memory-budget")) {
        (None,None)=>None,
        (Some(total),Some(sqlite))=>{
            anyhow::ensure!(["consume-bounded","census"].contains(&command.as_str()),"common memory is supported only for bounded consumer/census");
            Some(slice::shared_memory::SharedMemory::new(total.parse()?,options.get("--memory-budget").context("--memory-budget required")?.parse()?,sqlite.parse()?)?)
        },
        _=>bail!("common and SQLite memory budgets must be supplied together"),
    };
    let completed=(||->Result<Value>{
    let db=options.get("--db").context("--db required")?;let opening=Instant::now();let mut store=Store::open(Path::new(db))?;let open_ns=opening.elapsed().as_nanos();
    if let Some(shared)=&shared {shared.configure_connection(&store.db)?;}
    let operation=(||->Result<Value> {Ok(match command.as_str() {
        "produce"=>{
            filegroup::enable_source_ingest();
            let workspace=Path::new(options.get("--workspace").context("--workspace required")?);
            let targets=options.get("--targets").context("--targets required")?.split(',').map(String::from).collect::<Vec<_>>();
            filegroup::produce(&store,workspace,&targets)?
        },
        "consume"|"consume-bounded"|"exact"|"warm"=>{
            let context=options.get("--context").context("--context required")?;let label=options.get("--label").context("--label required")?;
            let n=if command=="warm" {options.get("--count").map(|x|x.parse::<usize>()).transpose()?.unwrap_or(50)}else{1};
            let mut samples=Vec::new();let mut value=Value::Null;
            for _ in 0..n {
                let (lease,bytes,lookup)=store.acquire(context,label)?;
                if flags.contains(&"--hold".into()) {emit(&json!({"event":"lease_held","root":lease.root}))?;ack()?;}
                let restored=(||->Result<Value>{
                    let root:filegroup::Root=serde_json::from_slice(&bytes)?;
                    anyhow::ensure!(root.context==*context && root.label==*label,"binding identity mismatch");
                    if command=="consume-bounded" {
                        let domain=match &shared {Some(s)=>s.records(),None=>slice::budget::Budget::new(options.get("--memory-budget").context("--memory-budget required")?.parse()?)?};
                        accounted::consume_in_domain(&store,&lease.root,Path::new(options.get("--out").context("--out required")?),domain,
                            options.get("--cache-bytes").context("--cache-bytes required")?.parse()?,flags.contains(&"--hold-decoded".into()),flags.contains(&"--project-records".into()))
                    } else if command=="consume" {filegroup::consume(&store,&root,options.get("--out").map(Path::new))} else {Ok(json!({"root":lease.root,"source_reads":filegroup::source_attempts()}))}
                })();
                let release_ns=store.release(lease)?;
                value=restored?;samples.push(json!({"lookup":lookup,"release_ns":release_ns}));
            }
            json!({"result":value,"samples":samples,"record_reads":store.reads.get()})
        },
        "gc"=>store.gc()?,
        "census"=>{
            let domain=match &shared {Some(s)=>s.records(),None=>slice::budget::Budget::new(options.get("--memory-budget").context("--memory-budget required")?.parse()?)?};
            accounted::census_in_domain(&store,domain,options.get("--cache-bytes").context("--cache-bytes required")?.parse()?,flags.contains(&"--project-records".into()))?
        },
        "unbind"|"revoke"=>{let context=options.get("--context").context("--context required")?;let label=options.get("--label").context("--label required")?;json!({"changed":store.unbind(context,label,command=="revoke")?})},
        "counts"=>store.counts()?,
        _=>bail!("unknown command")
    })})();
    let sqlite_before_close=slice::sqlite_memory::connection(&store.db)?;
    drop(store);let sqlite=json!({"before_close":sqlite_before_close,"after_close":slice::sqlite_memory::global()});
    let mut result=operation.map_err(|error|error.context(format!("sqlite_cleanup={sqlite}")))?;
    result["sqlite_memory"]=sqlite;result["open_ns"]=json!(open_ns);result["native_wall_ns"]=json!(total.elapsed().as_nanos());
    result["command"]=json!(command);result["source_host_access_attempts"]=json!(filegroup::source_attempts());Ok(result)
    })();
    let mut result=if let Some(shared)=shared {
        let cleanup=shared.finish()?;
        let mut value=completed.map_err(|error|error.context(format!("shared_memory_cleanup={cleanup}")))?;
        value["shared_memory"]=cleanup;value
    }else{completed?};
    if let Some(generation)=&generation {result["generation"]=json!(generation.id);}
    result["native_wall_ns"]=json!(total.elapsed().as_nanos());emit(&result)?;
    if flags.contains(&"--ack".into()) {ack()?;}
    Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
