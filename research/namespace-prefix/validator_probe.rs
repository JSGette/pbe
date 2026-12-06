use std::sync::atomic::{AtomicU64,Ordering};
type Result<T> = std::result::Result<T, &'static str>;
macro_rules! ensure { ($cond:expr,$msg:expr) => {if !$cond {return Err($msg);}} }
static CALLS:AtomicU64=AtomicU64::new(0);
mod forest {
 pub fn name_valid(s:&str)->bool {
  super::CALLS.fetch_add(1,super::Ordering::Relaxed);
  raw::name_valid(s)
 }
 mod raw { NAME_FUNCTION }
}
mod old { use super::*; OLD_FUNCTION }
mod new { use super::*; NEW_FUNCTION
 pub fn state()->PathPrefixValidator{PathPrefixValidator::default()}
}
struct Probe { state:new::PathPrefixValidator, previous:String, cases:u64, accepted:u64, old_calls:u64, new_calls:u64 }
impl Probe {
 fn new()->Self{Self{state:new::state(),previous:String::new(),cases:0,accepted:0,old_calls:0,new_calls:0}}
 fn reset(&mut self){self.state=new::state();self.previous.clear();}
 fn check(&mut self,path:&str){
  let common=self.previous.bytes().zip(path.bytes()).take_while(|(a,b)|a==b).count();
  CALLS.store(0,Ordering::Relaxed);let a=old::path_valid(path);self.old_calls+=CALLS.load(Ordering::Relaxed);
  CALLS.store(0,Ordering::Relaxed);let b=self.state.validate(path,common);self.new_calls+=CALLS.load(Ordering::Relaxed);
  assert_eq!(a,b,"previous={:?} current={:?}",self.previous,path);
  self.cases+=1;if a.is_ok(){self.accepted+=1;self.previous=path.to_owned();}else{self.reset();}
 }
}
fn main(){
 let mut p=Probe::new();
 p.check("");
 for a in 0..128u8 {p.check(std::str::from_utf8(&[a]).unwrap());for b in 0..128u8 {p.check(std::str::from_utf8(&[a,b]).unwrap());}}
 let alphabet=b"aA0./_";for len in 1..=5 {for mut x in 0usize..alphabet.len().pow(len){let mut v=vec![0;len as usize];for b in &mut v{*b=alphabet[x%alphabet.len()];x/=alphabet.len();}p.check(std::str::from_utf8(&v).unwrap());}}
 let edges=["a","a/b","a/b/c","a/bb","a/b/c/d","a/CON","a/con.txt","a/COM1","a/com0","a/LPT9","a/LPT0","a//b","a/","/a","a/..","a/.","a/b.","a/b ","a/é","a/b\\c","a/PRN","a/NUL.txt","a/aux","a/auxiliary"];
 for a in edges {for b in edges{p.reset();p.check(a);p.check(b);}}
 for len in [0,1,127,128,129,4095,4096,4097] {let s="a".repeat(len);for prefix in ["","a/","a/b/"]{p.check(&format!("{prefix}{s}"));}}
 for depth in [1,2,1023,1024,1025,2048] {let s=vec!["a";depth].join("/");p.reset();p.check(&s);for suffix in ["/a","/CON","//a","a","/"]{p.check(&format!("{s}{suffix}"));}}
 for len in [126,127,128,129] {let base=format!("a/{}", "b".repeat(len));p.reset();p.check(&base);p.check(&format!("{base}x"));p.check(&format!("{base}/c"));}
 // Exact 4095/4096/4097-byte paths with valid-size components.
 for tail in [127,128,129]{let s=format!("{}/{}",vec!["a".repeat(127);31].join("/"),"a".repeat(tail));p.reset();p.check(&s);p.check(&format!("{s}/b"));}
 let mut rng=0x9e3779b97f4a7c15u64;
 for i in 0..200000 {
  rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;
  let mut path=if i%3==0{String::new()}else{p.previous.chars().take((rng as usize)%(p.previous.len()+1)).collect()};
  let n=(rng%33)as usize;for _ in 0..n{rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;path.push(b"abcABC012./_- "[rng as usize%13]as char);}
  p.check(&path);
 }
 let mut ladder=Probe::new();let mut paths=Vec::new();
 for depth in 1..1024{let s=vec!["d";depth].join("/");paths.push(s.clone());paths.push(format!("{s}/f"));}
 paths.sort();for path in &paths{ladder.check(path);}
 assert!(ladder.new_calls*100 < ladder.old_calls);
 println!("{{\"status\":\"pass\",\"cases\":{},\"accepted\":{},\"old_component_calls\":{},\"new_component_calls\":{},\"ladder_cases\":{},\"ladder_old_calls\":{},\"ladder_new_calls\":{}}}",p.cases,p.accepted,p.old_calls,p.new_calls,ladder.cases,ladder.old_calls,ladder.new_calls);
}
