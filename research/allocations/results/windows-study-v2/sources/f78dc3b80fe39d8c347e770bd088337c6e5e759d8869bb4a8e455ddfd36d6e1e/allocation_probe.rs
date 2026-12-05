//! Diagnostic-only successful allocation traffic. No live-heap or RSS claim.
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::marker::PhantomData;
use std::rc::Rc;

#[derive(Clone, Copy, Default, Debug)]
pub struct Traffic {
    pub bytes: u64,
    pub calls: u64,
    pub largest: u64,
    pub overflow: bool,
}
impl Traffic {
    fn add(&mut self, size: usize) {
        let (bytes, overflow) = self.bytes.overflowing_add(size as u64);
        self.bytes = if overflow { u64::MAX } else { bytes };
        self.overflow |= overflow || self.calls == u64::MAX;
        self.calls = self.calls.saturating_add(1);
        self.largest = self.largest.max(size as u64);
    }
}
#[derive(Clone, Copy)]
struct State { active: bool, traffic: Traffic }
thread_local! {
    // Const, non-Drop TLS; no formatting, locks, heap allocations or panic in hooks.
    static STATE: Cell<State> = const { Cell::new(State { active: false,
        traffic: Traffic { bytes: 0, calls: 0, largest: 0, overflow: false } }) };
}
fn record(size: usize, ptr: *mut u8) {
    if ptr.is_null() { return; }
    let _ = STATE.try_with(|cell| {
        let mut state = cell.get();
        if state.active { state.traffic.add(size); cell.set(state); }
    });
}
pub struct Meter;
// SAFETY: all pointers, layouts and sizes are forwarded unchanged to System.
// Observation never dereferences pointers, changes allocation ownership, or
// unwinds. Realloc failure leaves the old allocation and traffic unchanged.
unsafe impl GlobalAlloc for Meter {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let ptr = unsafe { System.alloc(layout) }; record(layout.size(), ptr); ptr
    }
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        let ptr = unsafe { System.alloc_zeroed(layout) }; record(layout.size(), ptr); ptr
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) };
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        let next = unsafe { System.realloc(ptr, layout, new_size) };
        record(new_size, next); next
    }
}
#[global_allocator]
static ALLOCATOR: Meter = Meter;

// !Send/!Sync: the scope must finish on the thread whose requests it measures.
pub struct Scope { active: bool, _thread: PhantomData<Rc<()>> }
impl Scope {
    pub fn begin() -> Option<Self> {
        STATE.with(|cell| {
            if cell.get().active { return None; }
            cell.set(State { active: true, traffic: Traffic::default() });
            Some(Self { active: true, _thread: PhantomData })
        })
    }
    pub fn finish(mut self) -> Traffic {
        self.active = false;
        STATE.with(|cell| { let mut state=cell.get(); state.active=false; cell.set(state); state.traffic })
    }
}
impl Drop for Scope {
    fn drop(&mut self) {
        if self.active { let _=STATE.try_with(|cell| {let mut s=cell.get();s.active=false;cell.set(s);}); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    // Direct trait calls deliberately test the wrapper, without relying on the
    // optimizer keeping a source-level Box or Vec allocation alive.
    #[test]
    fn forwards_alignment_zeroing_realloc_and_counts_freed_requests() {
        let scope=Scope::begin().unwrap();
        unsafe {
            let layout=Layout::from_size_align(64,4096).unwrap();
            let ptr=ALLOCATOR.alloc_zeroed(layout);assert!(!ptr.is_null());
            assert_eq!(ptr as usize%4096,0);
            assert!(std::slice::from_raw_parts(ptr,64).iter().all(|x|*x==0));
            ptr.write(42);
            let next=ALLOCATOR.realloc(ptr,layout,128);assert!(!next.is_null());
            assert_eq!(next as usize%4096,0);assert_eq!(next.read(),42);
            ALLOCATOR.dealloc(next,Layout::from_size_align(128,4096).unwrap());
            let layout=Layout::from_size_align(32,8).unwrap();
            let ptr=ALLOCATOR.alloc(layout);assert!(!ptr.is_null());ALLOCATOR.dealloc(ptr,layout);
        }
        let traffic=scope.finish();assert_eq!(traffic.bytes,224);assert_eq!(traffic.calls,3);
        assert_eq!(traffic.largest,128);assert!(!traffic.overflow);
    }
    #[test]
    fn nested_scope_cannot_reset_outer_and_drop_allows_reuse() {
        let outer=Scope::begin().unwrap();assert!(Scope::begin().is_none());drop(outer);
        assert_eq!(Scope::begin().unwrap().finish().bytes,0);
        let outcome=std::panic::catch_unwind(|| {let _scope=Scope::begin().unwrap();panic!("test cleanup");});
        assert!(outcome.is_err());assert!(Scope::begin().is_some());
    }
    #[test]
    fn other_threads_have_independent_scopes() {
        let barrier=std::sync::Arc::new(std::sync::Barrier::new(2));let other=barrier.clone();
        let thread=std::thread::spawn(move || {
            other.wait();let scope=Scope::begin().unwrap();
            unsafe {let l=Layout::from_size_align(71,8).unwrap();let p=ALLOCATOR.alloc(l);assert!(!p.is_null());ALLOCATOR.dealloc(p,l);}
            scope.finish()
        });
        barrier.wait();let scope=Scope::begin().unwrap();
        unsafe {let l=Layout::from_size_align(137,8).unwrap();let p=ALLOCATOR.alloc(l);assert!(!p.is_null());ALLOCATOR.dealloc(p,l);}
        let own=scope.finish();let other=thread.join().unwrap();
        assert_eq!(own.bytes,137);assert_eq!(other.bytes,71);
    }
    #[test]
    fn saturation_is_reported_without_wrapping_or_panicking() {
        let mut traffic=Traffic {bytes:u64::MAX-3,calls:u64::MAX,largest:0,overflow:false};
        traffic.add(8);assert_eq!(traffic.bytes,u64::MAX);assert_eq!(traffic.calls,u64::MAX);assert!(traffic.overflow);
    }
}
