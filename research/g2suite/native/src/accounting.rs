use std::alloc::{GlobalAlloc,Layout,System};
use std::sync::atomic::{AtomicU64,Ordering::Relaxed};
use serde_json::{json,Value};
pub struct Counted;
static LIVE:AtomicU64=AtomicU64::new(0);static PEAK:AtomicU64=AtomicU64::new(0);static TOTAL:AtomicU64=AtomicU64::new(0);
fn add(n:usize){let live=LIVE.fetch_add(n as u64,Relaxed)+n as u64;PEAK.fetch_max(live,Relaxed);TOTAL.fetch_add(n as u64,Relaxed);}
unsafe impl GlobalAlloc for Counted{
 unsafe fn alloc(&self,l:Layout)->*mut u8{let p=unsafe{System.alloc(l)};if !p.is_null(){add(l.size());}p}
 unsafe fn alloc_zeroed(&self,l:Layout)->*mut u8{let p=unsafe{System.alloc_zeroed(l)};if !p.is_null(){add(l.size());}p}
 unsafe fn dealloc(&self,p:*mut u8,l:Layout){LIVE.fetch_sub(l.size()as u64,Relaxed);unsafe{System.dealloc(p,l)}}
 unsafe fn realloc(&self,p:*mut u8,l:Layout,n:usize)->*mut u8{let q=unsafe{System.realloc(p,l,n)};if !q.is_null(){LIVE.fetch_sub(l.size()as u64,Relaxed);add(n);}q}
}
#[global_allocator]static ALLOC:Counted=Counted;
pub fn snapshot()->Value{json!({"rust_live_bytes":LIVE.load(Relaxed),"rust_peak_bytes":PEAK.load(Relaxed),"rust_total_allocated":TOTAL.load(Relaxed),"scope":"Rust requested bytes; excludes native DB allocations and allocator overhead"})}
