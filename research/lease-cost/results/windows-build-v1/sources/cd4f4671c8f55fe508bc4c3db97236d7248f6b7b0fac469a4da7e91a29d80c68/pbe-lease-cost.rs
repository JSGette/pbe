#![allow(dead_code)]
#[path="../../../lease-cost/generated/store.rs"] mod store;
#[path="../slice/sqlite_memory.rs"] mod sqlite_memory;
use anyhow::{Context,Result,ensure};
use serde::Deserialize;
use serde_json::json;
use std::{collections::BTreeMap,io::{self,Write},path::Path,time::Instant};
#[derive(Deserialize)] struct Root {schema:String,label:String,node:String,context:String}
fn run()->Result<()> {
    let total=Instant::now();let mut args=std::env::args().skip(1);let mut options=BTreeMap::new();let mut ack=false;
    while let Some(key)=args.next() {if key=="--ack" {ack=true;} else {options.insert(key,args.next().context("missing value")?);}}
    let option=|key:&str|->Result<&str>{Ok(options.get(key).with_context(||format!("missing {key}"))?.as_str())};
    let start=Instant::now();let mut store=store::Store::open(Path::new(option("--db")?))?;let open_ns=start.elapsed().as_nanos();
    let instrument=option("--instrument")?;ensure!(matches!(instrument,"on"|"off"),"invalid instrumentation mode");
    store.instrument=instrument=="on";let n:usize=option("--count")?.parse()?;ensure!((1..=1000).contains(&n),"invalid count");
    let context=option("--context")?;let label=option("--label")?;let mut samples=Vec::new();let mut root_id=String::new();
    for _ in 0..n {
        let (lease,bytes,lookup)=store.acquire(context,label)?;
        let acquire_stages=store.take_stages();let root:Root=serde_json::from_slice(&bytes)?;
        ensure!(root.context==context&&root.label==label,"binding identity mismatch");root_id=lease.root.clone();
        let release_ns=store.release(lease)?;let release_stages=store.take_stages();
        samples.push(json!({"lookup":lookup,"release_ns":release_ns,"acquire_stages":acquire_stages,"release_stages":release_stages}));
    }
    let reads=store.reads.get();let sqlite=sqlite_memory::connection(&store.db)?;drop(store);
    println!("{}",json!({"instrument":instrument,"result":{"root":root_id},"record_reads":reads,"samples":samples,"open_ns":open_ns,
        "sqlite_memory":{"before_close":sqlite,"after_close":sqlite_memory::global()},"native_wall_ns":total.elapsed().as_nanos()}));
    io::stdout().flush()?;if ack {let mut input=String::new();io::stdin().read_line(&mut input)?;}Ok(())
}
fn main(){if let Err(error)=run(){eprintln!("{error:#}");std::process::exit(1);}}
