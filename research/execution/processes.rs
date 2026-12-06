use super::*;
use serde::{Serialize,Deserialize};
use sha2::{Digest,Sha256};
use std::{io::Read,process::{Child,Command,Stdio},time::Duration};
#[derive(Serialize,Deserialize)]#[serde(deny_unknown_fields)]
pub struct Input{pub flavor:String,pub inputs:Vec<Vec<u8>>,pub delay_ms:u64}
pub fn output(input:&Input)->Result<Vec<u8>>{
 ensure!(input.flavor.len()<=4096&&input.inputs.len()<=32&&input.inputs.iter().map(Vec::len).sum::<usize>()<=1<<20,"action input bound");
 ensure!(input.flavor!="__fail__","requested deterministic action failure");
 // Exact byte contract from pbe-action-tool/v1; transport is now bounded pipes.
 let mut h=Sha256::new();h.update(b"PBE-action-tool/v1\0");h.update((input.flavor.len()as u64).to_le_bytes());h.update(input.flavor.as_bytes());
 for bytes in &input.inputs{h.update((bytes.len()as u64).to_le_bytes());h.update(hex(&Sha256::digest(bytes)).as_bytes());}
 Ok(format!("{}\n",hex(&h.finalize())).into_bytes())
}
pub fn leaf()->Result<()>{
 let mut bytes=Vec::new();io::stdin().take((8<<20)+1).read_to_end(&mut bytes)?;ensure!(bytes.len()<=8<<20,"leaf packet bound");let input:Input=serde_json::from_slice(&bytes)?;ensure!(input.delay_ms<=10000,"delay bound");
 let bytes=output(&input)?;std::thread::sleep(Duration::from_millis(input.delay_ms));io::stdout().write_all(&bytes)?;io::stdout().flush()?;Ok(())
}
pub struct Active{pub child:Child,pub node:String,pub key:Vec<u8>,pub attempt:Vec<u8>,pub expected:Vec<u8>,pub start:Instant,pub reaped:bool}
impl Drop for Active{fn drop(&mut self){if !self.reaped{let _=self.child.kill();let _=self.child.wait();}}}
pub fn spawn(node:String,key:Vec<u8>,attempt:Vec<u8>,input:Input,containment:&crate::lifetime::Containment)->Result<Active>{
 // Failure remains a child failure; parent computes an oracle only for success.
 let expected=if input.flavor=="__fail__"{vec![]}else{output(&input)?};let packet=serde_json::to_vec(&input)?;ensure!(packet.len()<=8<<20,"packet bound");
 let mut command=Command::new(std::env::current_exe()?);command.arg("--execution-leaf").env_clear().stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());containment.prepare(&mut command);
 let child=command.spawn()?;let mut task=Active{child,node,key,attempt,expected,start:Instant::now(),reaped:false};
 task.child.stdin.take().context("missing child stdin")?.write_all(&packet)?;Ok(task)
}
impl Active{
 pub fn receipt(&mut self)->Result<Vec<u8>>{let mut out=Vec::new();self.child.stdout.take().context("missing stdout")?.take(66).read_to_end(&mut out)?;ensure!(out==self.expected&&out.len()==65,"invalid child output");Ok(out)}
}
