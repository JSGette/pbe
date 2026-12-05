mod storage;
mod workloads;
mod accounting;
mod evaluator;
mod async_workers;
#[allow(dead_code)]mod original_store {include!("reference/store.rs");}
mod p04;
mod submitters;
use anyhow::Result;
use serde_json::{json,Value};
use std::{io::{self,Write},time::Instant};

fn run()->Result<Value>{let arg=std::env::args().nth(1).ok_or_else(||anyhow::anyhow!("JSON config argument required"))?;
 let config:Value=serde_json::from_str(&arg)?;match config["op"].as_str(){Some("eval")=>evaluator::run(&config),Some("reap-eval")=>evaluator::reap(&config),Some("inspect-eval")=>evaluator::inspect(&config),Some("seed-eval-inventory")=>evaluator::seed_inventory(&config),Some("p04")=>p04::run(&config),_=>workloads::run(&config)}}
fn main(){let start=Instant::now();let mut result=match run(){Ok(value)=>json!({"status":"pass","result":value,"native_ns":start.elapsed().as_nanos()as u64}),Err(e)=>json!({"status":"error","error":format!("{e:#}"),"native_ns":start.elapsed().as_nanos()as u64})};result["allocation"]=accounting::snapshot();
 println!("{result}");io::stdout().flush().unwrap();if std::env::args().any(|a|a=="--ack"){let mut ack=String::new();io::stdin().read_line(&mut ack).unwrap();}
 if result["status"]!="pass"{std::process::exit(2)}
}
