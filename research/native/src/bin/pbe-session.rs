#![allow(dead_code)]
#[path="../slice/store.rs"] mod store;
#[path="../slice/sqlite_memory.rs"] mod sqlite_memory;
#[path="../../../session/session.rs"] mod session;
use anyhow::{bail,ensure,Context,Result};
use serde_json::{json,Value};
use std::{collections::BTreeMap,io::{self,Write},path::Path,time::Instant};
use session::ReadSession;
fn emit(v:&Value)->Result<()> {println!("{v}");io::stdout().flush()?;Ok(())}
fn line()->Result<String> {let mut s=String::new();ensure!(io::stdin().read_line(&mut s)?>0,"input closed");Ok(s.trim().to_owned())}
fn check(bytes:&[u8],context:&str,label:&str)->Result<String>{
    let v:Value=serde_json::from_slice(bytes)?;ensure!(v["context"]==context&&v["label"]==label,"root identity mismatch");Ok(store::hash(bytes))
}
fn main_run()->Result<()> {
    let native=Instant::now();let mut args=std::env::args().skip(1);let command=args.next().context("command")?;
    let mut options=BTreeMap::new();let mut ack=false;
    while let Some(k)=args.next(){if k=="--ack" {ack=true;} else {options.insert(k,args.next().context("option value")?);}}
    let opt=|k:&str|->Result<&str>{Ok(options.get(k).with_context(||format!("missing {k}"))?.as_str())};
    let opening=Instant::now();let mut db=store::Store::open(Path::new(opt("--db")?))?;let open_ns=opening.elapsed().as_nanos();
    let context=options.get("--context").map(String::as_str).unwrap_or("session-context");
    let label=options.get("--label").map(String::as_str).unwrap_or("//:session");
    let count:usize=options.get("--count").map(|v|v.parse()).transpose()?.unwrap_or(1024);
    let value=match command.as_str(){
        "seed"=>db.transaction(||{
            let mut roots=Vec::new();
            for version in [1,2] {let child=db.put("blob",format!("child-{version}").as_bytes(),&[])?;
                let root=db.json("target",&json!({"context":context,"label":label,"version":version}),&[child])?;roots.push(root);}
            db.bind(context,label,&roots[0])?;Ok(json!({"roots":roots,"context":context,"label":label}))
        })?,
        "counts"=>db.counts()?,"gc"=>db.gc()?,
        "unbind"|"revoke"=>json!({"changed":db.unbind(context,label,command=="revoke")?}),
        "rebind"=>{db.transaction(||{db.db.execute("DELETE FROM bindings WHERE context=? AND label=?",rusqlite::params![context,label])?;db.bind(context,label,opt("--root")?)?;Ok(())})?;json!({"rebound":true})},
        "corrupt"=>{db.transaction(||{db.db.execute("UPDATE records SET data=X'00' WHERE id=?",[opt("--root")?])?;Ok(())})?;json!({"corrupted":true})},
        "bench"=>{
            ensure!((1..=session::MAX_REQUESTS).contains(&count),"invalid count");let mode=opt("--mode")?;
            let mut samples=Vec::with_capacity(count);let mut releases=Vec::new();let mut root=String::new();let mut digest=String::new();
            let batch=Instant::now();
            if mode=="baseline" {
                for _ in 0..count {
                    let request=Instant::now();let (lease,bytes,lookup)=db.acquire(context,label)?;let response_ns=request.elapsed().as_nanos();
                    let current=check(&bytes,context,label)?;
                    if root.is_empty(){root=lease.root.clone();digest=current;}else{ensure!(root==lease.root&&digest==current,"result drift");}
                    releases.push(db.release(lease)?);samples.push(json!({"response_ns":response_ns,"lookup":lookup}));
                }
            } else if mode=="session" {
                let request=Instant::now();let (mut s,bytes,lookup)=ReadSession::open(&mut db,context,label,count)?;let response_ns=request.elapsed().as_nanos();
                root=s.root().into();digest=check(&bytes,context,label)?;samples.push(json!({"response_ns":response_ns,"lookup":lookup}));drop(bytes);
                for _ in 1..count {let request=Instant::now();let (bytes,lookup)=s.read()?;let response_ns=request.elapsed().as_nanos();
                    ensure!(check(&bytes,context,label)?==digest,"result drift");samples.push(json!({"response_ns":response_ns,"lookup":lookup}));}
                releases.push(s.close()?);
            } else {bail!("invalid mode");}
            json!({"mode":mode,"count":count,"root":root,"data_sha256":digest,"samples":samples,"release_ns":releases,"batch_ns":batch.elapsed().as_nanos(),"record_reads":db.reads.get()})
        },
        "serve"=>{
            let (mut s,bytes,lookup)=ReadSession::open(&mut db,context,label,count)?;
            emit(&json!({"event":"held","root":s.root(),"data_sha256":check(&bytes,context,label)?,"lookup":lookup}))?;drop(bytes);
            loop {
                let instruction=line()?;
                match instruction.as_str(){
                    "close"=>{let ns=s.close()?;emit(&json!({"event":"closed","release_ns":ns}))?;break;},
                    "drop"=>{drop(s);emit(&json!({"event":"dropped"}))?;break;},
                    "read"|"read-paused"=>{
                        let r=if instruction=="read-paused" {s.read_with_admission_hook(||{emit(&json!({"event":"admitted"}))?;ensure!(line()?=="continue","barrier cancelled");Ok(())})} else {s.read()};
                        match r {
                            Ok((bytes,lookup))=>emit(&json!({"event":"read","root":s.root(),"data_sha256":check(&bytes,context,label)?,"lookup":lookup}))?,
                            Err(e)=>{drop(s);emit(&json!({"event":"rejected","error":format!("{e:#}")}))?;break;}
                        }
                    },
                    _=>bail!("unknown session instruction")
                }
            }
            return Ok(());
        },
        _=>bail!("unknown command")
    };
    let sqlite=sqlite_memory::connection(&db.db)?;let closing=Instant::now();drop(db);let close_ns=closing.elapsed().as_nanos();
    emit(&json!({"value":value,"open_ns":open_ns,"close_ns":close_ns,"native_ns":native.elapsed().as_nanos(),"sqlite_memory":{"before_close":sqlite,"after_close":sqlite_memory::global()}}))?;
    if ack {line()?;}Ok(())
}
fn main(){if let Err(e)=main_run(){eprintln!("{e:#}");std::process::exit(1);}}
