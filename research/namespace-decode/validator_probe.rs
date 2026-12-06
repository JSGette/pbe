use std::alloc::{GlobalAlloc,Layout,System};
use std::sync::atomic::{AtomicU64,Ordering};
static ALLOCS:AtomicU64=AtomicU64::new(0);
struct Count;
unsafe impl GlobalAlloc for Count {
 unsafe fn alloc(&self,l:Layout)->*mut u8{ALLOCS.fetch_add(1,Ordering::Relaxed);unsafe{System.alloc(l)}}
 unsafe fn dealloc(&self,p:*mut u8,l:Layout){unsafe{System.dealloc(p,l)}}
 unsafe fn realloc(&self,p:*mut u8,l:Layout,n:usize)->*mut u8{ALLOCS.fetch_add(1,Ordering::Relaxed);unsafe{System.realloc(p,l,n)}}
}
#[global_allocator]static A:Count=Count;
#[derive(Default)]struct Stats{cases:u64,accepted:u64,old_allocations:u64,new_allocations:u64}
impl Stats{fn check(&mut self,s:&str){
 let before=ALLOCS.load(Ordering::Relaxed);let a=old::name_valid(std::hint::black_box(s));let middle=ALLOCS.load(Ordering::Relaxed);let b=new::name_valid(std::hint::black_box(s));let after=ALLOCS.load(Ordering::Relaxed);
 assert_eq!(a,b,"name mismatch: {:?}",s);self.cases+=1;self.accepted+=a as u64;self.old_allocations+=middle-before;self.new_allocations+=after-middle;
}}
fn main(){let mut stats=Stats::default();stats.check("");
 for a in 0..128u8{stats.check(std::str::from_utf8(&[a]).unwrap());for b in 0..128u8{stats.check(std::str::from_utf8(&[a,b]).unwrap());}}
 let alphabet=b"aAcCoOmMlLpPtTnNuUrRxX.019_-/";
 for len in 0..=4u32{for mut code in 0..alphabet.len().pow(len){let mut bytes=vec![0;len as usize];for b in &mut bytes{*b=alphabet[code%alphabet.len()];code/=alphabet.len();}stats.check(std::str::from_utf8(&bytes).unwrap());}}
 let mut stems=vec!["CON".to_string(),"PRN".to_string(),"AUX".to_string(),"NUL".to_string()];for i in 0..=9{stems.push(format!("COM{i}"));stems.push(format!("LPT{i}"));}
 for stem in stems{for mask in 0..(1<<stem.len()){let bytes:Vec<_>=stem.bytes().enumerate().map(|(i,b)|if mask&(1<<i)!=0{b.to_ascii_lowercase()}else{b}).collect();let case=std::str::from_utf8(&bytes).unwrap();for ext in ["",".txt",".",".x.y"," ",":x","_x"]{stats.check(&format!("{case}{ext}"));}}}
 for len in [0,1,2,3,4,127,128,129,130]{for c in ["a","A","9",".","-","_"]{stats.check(&c.repeat(len));}}
 for s in ["é","CONé","АUX","a\u{200b}","\0","a/b","a\\b","a b","a:b"]{stats.check(s);}
 let mut rng=0x5eed1234abcd9876u64;for i in 0..200000{rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;let len=(rng%141)as usize;let mut bytes=Vec::with_capacity(len);for _ in 0..len{rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;bytes.push(if i%4==0{(rng%128)as u8}else{alphabet[(rng as usize)%alphabet.len()]});}stats.check(std::str::from_utf8(&bytes).unwrap());}
 assert_eq!(stats.new_allocations,0);assert!(stats.old_allocations>100000);
 println!("{{\"status\":\"pass\",\"cases\":{},\"accepted\":{},\"old_allocations\":{},\"new_allocations\":{}}}",stats.cases,stats.accepted,stats.old_allocations,stats.new_allocations);
}
