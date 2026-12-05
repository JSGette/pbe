# Bounded distinct-root pin group (preregistered 2026-12-05)

Continue the one-root session experiment with different exact labels/roots.
Candidate: one immutable `pin-group` record whose refs name the roots, and one
existing durable lease on that record. Admit all requested bindings and publish
the group/edges/lease atomically under the existing Store transaction. Reuse
Store::put/new_lock/release/gc/recovery, keeping the original Store unchanged.
No schema/dependency change; WAL/FULL, sync_all, mmap=0, 8 MiB SQLite cache.

Each member read rechecks current admitted binding/root and integrity. Pinning
does not validate or return every root payload in advance. A malformed member
fails when read. Binding SELECT is admission's linearization point; an admitted
read may finish after concurrent unbind, protected by the group lease. A changed
root requires reacquisition. No decoded-result cache or source API.

Explicit close calls original release, then a separate bounded reclamation
transaction for this group record only, if no lease, binding or incoming edge
references it. Charge this extra commit and metadata creation/deletion to the
candidate's complete batch. This is not a full inventory GC. Ordinary full GC
remains responsible for unreachable member closures and crash leftovers. Shared
groups must survive another live owner. Drop attempts the same cleanup; explicit
close reports failures. Never delete another owner's group or live closure.

Bounds: 1..1024 distinct labels, context <=4096 bytes, total label bytes <=64 KiB,
canonical 64-character root IDs; at most 1024 reads per group. No idle timeout;
the union of reachable closures remains pinned until close/death. The root/key
bound does not bound transitive disk retention. No streaming partial release,
multi-context API, arbitrary value ByteBudget, power-loss claim or evaluator.

## Correctness before timing

Native small disjoint fixtures with independent Python root/group identity
oracle. Verify close/Drop, count/key/duplicate limits, invalid indices, missing
or revoked member atomic admission, conflicting rebind and corrupted payload.
Interprocess barrier: pause a member read after binding admission, unbind all
members and run full GC, then finish the read. All pinned roots/children must
survive until close; next read must fail. Exercise cancellation, two owners,
shared group cleanup, process death before publication commit, after commit,
after release and during group reclaim. Recovery must preserve remaining owners
and eventually remove unbound roots, group metadata, lease rows and lock files.
Record retained counts before/after close and full GC, not only pass booleans.

## Paired performance

Windows NTFS E: and WSL ext4 in E:-hosted VHDX, serial timing; all targets,
binaries and new DBs on E:/ext4. Same O3/fat-LTO/native-CPU flags as previous
studies. Copy original G2 small (2004 records) and large (101000004 records)
fixtures. Add 1024 distinct target roots/bindings with a shared dependency on
the existing depth-1000/depth-1M root. Record exact resulting roots and original
input hashes. These are shared-closure synthetic roots, not arbitrary builds.

Same binary: baseline acquires/reads/releases each different root independently;
candidate publishes one group, reads each root exactly once, releases and
reclaims the group. Five alternating blocks, N=1/10/100/1000, two fixtures and
two hosts: 160 processes and 44440 successful distinct-root responses. Group
metadata must be absent before and after each timed batch: charge new group
publication, not an already prepared membership manifest. Do not retain or
silently reuse an orphan group between timed batches.

Report first result from before pinning begins; it includes waiting for the
whole membership publication. Report pin publication, per-member read, original
release, metadata reclaim and full batch separately, plus Store open/close,
native/process/OS CPU and memory. Do not divide full-batch cost by N and present
it as first-result latency. Include all regressions at N=1. No forced cold OS
cache; no builds/copies/hashes during timing. Keep preparation outside timing
and correctness ahead of performance; archive all failures and immutable sources.

Stop after finite correctness claims and complete paired measurements, regardless
of speedup. Successful auditing is not standalone P04 <=1ms, P03/P05, G2 or M0
acceptance. Defer real demand scheduling/large closures/memory/power-loss scope
explicitly rather than extrapolating from synthetic batches.
