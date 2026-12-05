#![allow(dead_code)]
mod store {include!("../slice/store.rs");include!("../../../multipin/group.rs");}
#[path="../slice/sqlite_memory.rs"] mod sqlite_memory;
use anyhow::{bail,ensure,Context,Result};
use serde_json::{json,Value};
use std::{collections::BTreeMap,io::{self,Write},path::Path,time::Instant};
fn emit(v:&Value)->Result<()>{println!("{v}");io::stdout().flush()?;Ok(())}
fn line()->Result<String>{let mut s=String::new();ensure!(io::stdin().read_line(&mut s)?>0,"input closed");Ok(s.trim().into())}
fn label(i:usize)->String{format!("//:g{i:04}")}
fn target(db:&store::Store,ctx:&str,i:usize,child:&str,version:u64)->Result<String>{db.json("target",&json!({"context":ctx,"label":label(i),"child":child,"version":version}),&[child.into()])}
fn check(bytes:&[u8],ctx:&str,key:&str)->Result<()>{let v:Value=serde_json::from_slice(bytes)?;ensure!(v["context"]==ctx&&v["label"]==key,"root identity mismatch");Ok(())}
fn run()->Result<()> {
    let native=Instant::now();let mut args=std::env::args().skip(1);let command=args.next().context("command")?;let mut opts=BTreeMap::new();let mut ack=false;
    while let Some(k)=args.next(){if k=="--ack"{ack=true;}else{opts.insert(k,args.next().context("option value")?);}}
    let opt=|k:&str|->Result<&str>{Ok(opts.get(k).with_context(||format!("missing {k}"))?.as_str())};
    let ctx=opts.get("--context").map(String::as_str).unwrap_or("group-context");let count:usize=opts.get("--count").map(|v|v.parse()).transpose()?.unwrap_or(3);ensure!(count<=2048,"CLI count limit");
    let mut labels=(0..count).map(label).collect::<Vec<_>>();
    match opts.get("--keys-test").map(String::as_str){Some("duplicate")=>{ensure!(count>=2,"duplicate test count");labels[1]=labels[0].clone();},Some("oversize")=>labels=vec!["x".repeat(65537)],None=>{},_=>bail!("unknown key test")}
    let opening=Instant::now();let mut db=store::Store::open(Path::new(opt("--db")?))?;let open_ns=opening.elapsed().as_nanos();
    let value=match command.as_str(){
        "seed"=>db.transaction(||{
            let mut roots=Vec::new();let mut children=Vec::new();for i in 0..count {
                let child=if let Some(id)=opts.get("--child"){id.clone()}else{db.put("blob",format!("group-child-{i}").as_bytes(),&[])?};
                let root=target(&db,ctx,i,&child,0)?;db.bind(ctx,&label(i),&root)?;children.push(child);roots.push(root);
            }Ok(json!({"roots":roots,"children":children,"context":ctx,"count":count}))
        })?,
        "counts"=>db.counts()?,"gc"=>db.gc()?,
        "unbind-all"=>{db.transaction(||{db.db.execute("DELETE FROM bindings WHERE context=?",[ctx])?;Ok(())})?;json!({"unbound":true})},
        "clear-bindings"=>{db.transaction(||{db.db.execute("DELETE FROM bindings",[])?;Ok(())})?;json!({"cleared":true})},
        "revoke"=>{let i:usize=opt("--index")?.parse()?;json!({"changed":db.unbind(ctx,&label(i),true)?})},
        "rebind"=>{let i:usize=opt("--index")?.parse()?;let root=db.transaction(||{
            let child=db.put("blob",format!("replacement-{i}").as_bytes(),&[])?;let root=target(&db,ctx,i,&child,1)?;
            db.db.execute("DELETE FROM bindings WHERE context=? AND label=?",rusqlite::params![ctx,label(i)])?;db.bind(ctx,&label(i),&root)?;Ok(root)
        })?;json!({"root":root})},
        "corrupt"=>{db.transaction(||{db.db.execute("UPDATE records SET data=X'00' WHERE id=?",[opt("--root")?])?;Ok(())})?;json!({"corrupted":true})},
        "retain-group"=>{let root=opt("--root")?;let edge=opt("--kind")?=="edge";db.transaction(||{
            let parent=if edge{db.put("holder",b"holder",&[root.into()])?}else{root.into()};db.bind("external","holder",&parent)?;Ok(())
        })?;json!({"retained":true})},
        "bench"=>{
            ensure!((1..=1024).contains(&count),"invalid benchmark count");let mode=opt("--mode")?;
            let mut roots=Vec::with_capacity(count);let mut samples=Vec::with_capacity(count);let mut releases=Vec::new();let mut pin=None;let mut close=None;
            let batch=Instant::now();
            if mode=="baseline"{
                for (i,key) in labels.iter().enumerate(){let start=Instant::now();let (lease,bytes,lookup)=db.acquire(ctx,key)?;let read_api_ns=start.elapsed().as_nanos();let response_ns=if i==0{batch.elapsed().as_nanos()}else{read_api_ns};
                    check(&bytes,ctx,key)?;roots.push(lease.root.clone());releases.push(db.release(lease)?);samples.push(json!({"read_api_ns":read_api_ns,"response_ns":response_ns,"lookup":lookup}));}
            }else if mode=="group"{
                let (mut group,stats)=store::PinGroup::open(&mut db,ctx,&labels)?;roots=group.roots();pin=Some(stats);
                for (i,key) in labels.iter().enumerate(){let start=Instant::now();let (bytes,lookup)=group.read(i)?;let read_api_ns=start.elapsed().as_nanos();let response_ns=if i==0{batch.elapsed().as_nanos()}else{read_api_ns};
                    check(&bytes,ctx,key)?;samples.push(json!({"read_api_ns":read_api_ns,"response_ns":response_ns,"lookup":lookup}));}
                let result=group.close()?;releases.push(result.release_ns);close=Some(result);
            }else{bail!("invalid mode");}
            let batch_ns=batch.elapsed().as_nanos();let id=store::identity("pin-group",b"group-v1",&roots);
            let present:bool=db.db.query_row("SELECT EXISTS(SELECT 1 FROM records WHERE id=?)",[&id],|r|r.get(0))?;ensure!(!present,"group metadata remains after benchmark");
            let leases:i64=db.db.query_row("SELECT count(*) FROM leases",[],|r|r.get(0))?;ensure!(leases==0,"benchmark lease leak");
            json!({"mode":mode,"count":count,"roots":roots,"group_id":id,"samples":samples,"release_ns":releases,"pin":pin,"close":close,"batch_ns":batch_ns,"record_reads":db.reads.get(),"group_absent_after":!present})
        },
        "serve"=>{
            let (mut group,stats)=store::PinGroup::open(&mut db,ctx,&labels)?;let roots=group.roots();emit(&json!({"event":"held","roots":roots,"pin":stats}))?;
            loop{let instruction=line()?;let parts=instruction.split_whitespace().collect::<Vec<_>>();match parts[0]{
                "close"=>{let c=group.close()?;emit(&json!({"event":"closed","close":c}))?;break;},
                "drop"=>{drop(group);emit(&json!({"event":"dropped"}))?;break;},
                "read"|"paused"=>{let i:usize=parts.get(1).context("read index")?.parse()?;
                    let result=if parts[0]=="paused"{group.read_with_hook(i,||{emit(&json!({"event":"admitted","index":i}))?;ensure!(line()?=="continue","barrier cancelled");Ok(())})}else{group.read(i)};
                    match result{Ok((bytes,lookup))=>{check(&bytes,ctx,&label(i))?;emit(&json!({"event":"read","index":i,"root":roots[i],"lookup":lookup}))?;},Err(e)=>{drop(group);emit(&json!({"event":"rejected","error":format!("{e:#}")}))?;break;}}
                },_=>bail!("unknown instruction")}}
            return Ok(());
        },_=>bail!("unknown command")
    };
    let sqlite=sqlite_memory::connection(&db.db)?;let closing=Instant::now();drop(db);let close_ns=closing.elapsed().as_nanos();
    emit(&json!({"value":value,"open_ns":open_ns,"close_ns":close_ns,"native_ns":native.elapsed().as_nanos(),"sqlite_memory":{"before_close":sqlite,"after_close":sqlite_memory::global()}}))?;
    if ack{line()?;}Ok(())
}
fn main(){if let Err(e)=run(){eprintln!("{e:#}");std::process::exit(1);}}
