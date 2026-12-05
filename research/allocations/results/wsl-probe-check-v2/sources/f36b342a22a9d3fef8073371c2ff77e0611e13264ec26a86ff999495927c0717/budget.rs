//! Explicit byte-domain admission, following SkyWalker ByteBudget's ownership
//! contract (Apache-2.0). This does not measure allocator or process RSS.
use anyhow::{ensure, Result};
use serde::Serialize;
use std::sync::{Arc, Condvar, Mutex};
use std::time::Duration;

#[derive(Default)]
struct RootState { epoch: u64 }
struct Root { state: Mutex<RootState>, changed: Condvar }
#[derive(Default)]
struct Usage { used: u64, peak: u64, denied: u64 }
struct Inner {
    limit: u64,
    root: Arc<Root>,
    usage: Mutex<Usage>,
    backing: Option<Arc<Reservation>>,
}
struct Reservation {
    owner: Arc<Inner>,
    state: Mutex<ReservationState>,
}
struct ReservationState {
    bytes: u64, closed: bool, released: bool, assigned: u64, borrowed: u64,
}
#[derive(Clone)]
pub struct Budget { inner: Arc<Inner> }
pub struct Lease { inner: Arc<Reservation> }
#[derive(Debug, Serialize)]
pub struct Snapshot { pub limit: u64, pub used: u64, pub peak: u64, pub denied: u64 }

// Every operation takes root.state first; inner mutexes are never held while
// recursing to ancestors. No callbacks run under the authority's root lock.
fn closed(reservation: &Reservation) -> bool {
    reservation.state.lock().unwrap().closed
        || reservation.owner.backing.as_ref().is_some_and(|p| closed(p))
}
fn release_closed(reservation: &Reservation) {
    let bytes = {
        let mut state = reservation.state.lock().unwrap();
        if !state.closed || state.released || state.borrowed != 0 { return; }
        state.released = true;
        state.bytes
    };
    reservation.owner.usage.lock().unwrap().used -= bytes;
    if let Some(parent) = &reservation.owner.backing {
        parent.state.lock().unwrap().borrowed -= bytes;
        release_closed(parent);
    }
}

impl Budget {
    pub fn new(limit: u64) -> Result<Self> {
        ensure!(limit > 0, "budget limit must be positive");
        Ok(Self { inner: Arc::new(Inner { limit,
            root: Arc::new(Root { state: Mutex::new(RootState::default()), changed: Condvar::new() }),
            usage: Mutex::new(Usage::default()), backing: None }) })
    }
    pub fn try_acquire(&self, bytes: u64) -> Result<Option<Lease>> {
        let _authority = self.inner.root.state.lock().unwrap();
        ensure!(bytes > 0 && bytes <= self.inner.limit, "request exceeds byte-domain limit");
        ensure!(!self.inner.backing.as_ref().is_some_and(|p| closed(p)), "parent admission closed");
        let mut usage = self.inner.usage.lock().unwrap();
        if bytes > self.inner.limit - usage.used { usage.denied += 1; return Ok(None); }
        usage.used += bytes; usage.peak = usage.peak.max(usage.used);
        if let Some(parent) = &self.inner.backing { parent.state.lock().unwrap().borrowed += bytes; }
        Ok(Some(Lease { inner: Arc::new(Reservation { owner: self.inner.clone(),
            state: Mutex::new(ReservationState { bytes, closed: false, released: false, assigned: 0, borrowed: 0 }) }) }))
    }
    pub fn snapshot(&self) -> Snapshot {
        let _authority = self.inner.root.state.lock().unwrap();
        let usage = self.inner.usage.lock().unwrap();
        Snapshot { limit: self.inner.limit, used: usage.used, peak: usage.peak, denied: usage.denied }
    }
    pub fn epoch(&self) -> u64 { self.inner.root.state.lock().unwrap().epoch }
    /// Notification only. Caller retries admission; no reservation or FIFO claim.
    pub fn wait_for_change(&self, epoch: u64, timeout: Duration) -> bool {
        let guard = self.inner.root.state.lock().unwrap();
        let (guard, _) = self.inner.root.changed.wait_timeout_while(guard, timeout, |s| s.epoch == epoch).unwrap();
        guard.epoch != epoch
    }
}
impl Lease {
    pub fn sub_budget(&self, capacity: u64) -> Result<Budget> {
        let _authority = self.inner.owner.root.state.lock().unwrap();
        ensure!(!closed(&self.inner), "parent admission closed");
        let mut state = self.inner.state.lock().unwrap();
        ensure!(capacity > 0 && capacity <= state.bytes - state.assigned, "sub-budgets exceed reservation");
        state.assigned += capacity;
        Ok(Budget { inner: Arc::new(Inner { limit: capacity, root: self.inner.owner.root.clone(),
            usage: Mutex::new(Usage::default()), backing: Some(self.inner.clone()) }) })
    }
    /// Release conservative workspace surplus only after scratch is destroyed.
    pub fn shrink(&self, bytes: u64) -> Result<()> {
        let mut authority = self.inner.owner.root.state.lock().unwrap();
        let delta = {
            let mut state = self.inner.state.lock().unwrap();
            ensure!(!state.closed && state.assigned == 0 && bytes > 0 && bytes <= state.bytes, "invalid reservation shrink");
            let delta = state.bytes - bytes; state.bytes = bytes; delta
        };
        self.inner.owner.usage.lock().unwrap().used -= delta;
        if let Some(parent) = &self.inner.owner.backing { parent.state.lock().unwrap().borrowed -= delta; }
        authority.epoch = authority.epoch.wrapping_add(1);
        drop(authority); self.inner.owner.root.changed.notify_all(); Ok(())
    }
    pub fn close(&self) {
        let mut authority = self.inner.owner.root.state.lock().unwrap();
        { let mut state = self.inner.state.lock().unwrap(); if state.closed { return; } state.closed = true; }
        release_closed(&self.inner); authority.epoch = authority.epoch.wrapping_add(1);
        drop(authority); self.inner.owner.root.changed.notify_all();
    }
}
impl Drop for Lease { fn drop(&mut self) { self.close(); } }

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn parent_credit_waits_for_nested_live_buffers() {
        let root = Budget::new(100).unwrap();
        let parent = root.try_acquire(100).unwrap().unwrap();
        let child = parent.sub_budget(80).unwrap();
        assert!(parent.sub_budget(21).is_err());
        let intermediate = child.try_acquire(60).unwrap().unwrap();
        let grandchild = intermediate.sub_budget(60).unwrap();
        let buffer = grandchild.try_acquire(40).unwrap().unwrap();
        parent.close(); parent.close(); drop(intermediate);
        assert_eq!(root.snapshot().used, 100);
        assert!(child.try_acquire(1).is_err()); assert!(grandchild.try_acquire(1).is_err());
        assert!(root.try_acquire(1).unwrap().is_none());
        drop(buffer); assert_eq!(root.snapshot().used, 0);
    }
    #[test]
    fn reserve_shrink_and_drop_unwind() {
        let root = Budget::new(100).unwrap();
        let lease = root.try_acquire(90).unwrap().unwrap(); lease.shrink(30).unwrap();
        assert_eq!(root.snapshot().used, 30); assert_eq!(root.snapshot().peak, 90);
        drop(lease); assert_eq!(root.snapshot().used, 0);
        assert!(root.try_acquire(u64::MAX).is_err()); assert!(root.try_acquire(0).is_err());
    }
    #[test]
    fn notification_cannot_miss_prior_release() {
        let root = Budget::new(1).unwrap(); let held = root.try_acquire(1).unwrap().unwrap();
        let observed = root.epoch(); assert!(root.try_acquire(1).unwrap().is_none());
        drop(held);
        assert!(root.wait_for_change(observed, Duration::from_secs(1)));
        assert!(root.try_acquire(1).unwrap().is_some());
    }
    #[test]
    fn concurrent_owners_never_oversubscribe() {
        let root = Budget::new(64).unwrap(); let barrier = Arc::new(std::sync::Barrier::new(8));
        std::thread::scope(|scope| {
            for _ in 0..8 { let root = root.clone(); let barrier = barrier.clone(); scope.spawn(move || {
                for _ in 0..1000 {
                    let lease = root.try_acquire(8).unwrap().unwrap();
                    let owned = vec![0_u8; 8]; barrier.wait();
                    assert_eq!(root.snapshot().used, 64); barrier.wait();
                    drop(owned); drop(lease); barrier.wait();
                }
            }); }
        });
        assert_eq!(root.snapshot().used, 0); assert_eq!(root.snapshot().peak, 64);
    }
}
