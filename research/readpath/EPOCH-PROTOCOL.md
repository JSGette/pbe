# Stage B: process-scoped shared GC epoch, 2026-12-06

Declared after Stage A and before implementing/measuring the candidate.

Reuse the P03 coarse lifetime idea: a live reader holds a shared kernel file lock
on one persistent, never-unlinked gate inode. Acquire the lock before a SQLite
read transaction and exact binding/admission/integrity lookup. Keep both until
the consumer releases the root; process death releases both. GC must acquire the
same lock exclusively before any destructive transaction; contention returns an
explicit deferred result. Publication retains WAL/FULL and canonical IDs.
Read leases themselves are process lifetime state, with no promise to survive
process death. They are not durable resumable references or remote leases.

The reference arm keeps the unchanged per-root durable lease protocol. Both arms
use the same ROWID fixture and binary, same 8MiB SQLite cache, same root and chunk
bytes, integrity checks, admission and complete acquire/release timer boundaries.
No output tree or artifact materialization is added. Every GC caller in a
candidate fixture must participate; this is a separate disposable cache format,
not a drop-in update for an existing Store with uncoordinated legacy processes.

## Required correctness before timings

- Independent root/payload oracle; 0/1/3/64 chunk demand; incorrect context/type,
  missing/corrupt root/chunk and invalid index fail closed without leaked lock.
- Revocation blocks new admission but existing consumer can finish. Unbind then
  GC cannot reclaim a held graph. Two independent processes: first close/death
  does not unblock GC; last close/death does. No unlink/recreate of the gate.
- Hold vs GC race, duplicate publications/conflicting binding, fresh-process
  recovery, terminated holder at handshake, and missing/invalid gate fail closed.
- At least 10k independently seeded finite model schedules of reader arrival,
  publication, revocation, release, death and GC; clearly separate model from real
  process tests. Reuse earlier canonical-record publication proof unchanged.
- Record the drawback: a stalled reader defers all GC and holds a SQLite snapshot.
  Under controlled writes report WAL/database bytes and pending garbage before,
  during and after release/checkpoint. Never claim bounded disk usage without
  admission quota; a new root cannot inherit stale admission from another lease.

## Measurements

Five counterbalanced blocks, same binary and per-operation integrity validation.
Small-root and 64x1MiB fixtures, 100 sequential standalone acquire/release calls
per process for warm repeated latency (first call separately); full process
restart/open measured separately. Chunk demand 0/1/3/64 has five fresh-process
observations per mode. Verified WSL guest cold: checkpoint/fsync/fadvise and
mincore==0 before each of five small-root/large-root reads per mode; no Windows
or host/VHD/device cold claim. Performance hosts run strictly serially.

Add the existing depth1M/unrelated100M fixture if the candidate is correct; do not
copy or scan it during timings. Record SQL access census and zero semantic/source
work. p95<=1ms warm/<=5ms guest-cold is an observed threshold, not certification
of power-cut durability, distributed GC, pack relocation, bounded lifetime/quota
or the complete G2/M0. Publish every block and negative result.
