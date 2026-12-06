# Shared memory admission in the minimal CAS/AC/evaluator composition

Parent e069d10. Owner-directed M0 closure; namespace optimization remains frozen.
Apply lean-build: reuse immutable c3 shared-catalog composition, v9 evaluator/
worker state machines, pg1 exact pack reads; no new allocator, runtime or format.

The experiment distinguishes three quantities: admitted reservation windows,
actual Rust/SQLite allocations, and OS resident peak. Logical-file quota is a
separate input. A low RSS or a counter alone is not admission or owner completeness.

Finite supported composition: sealed numeric chain/fanout/hot/branch/failure,
plus indivisible atomic buffers and real CAS-pack I/O (independent/shared child).
The existing canonical source/plan/context/target envelope and local AC remain.
Reader guards continue to pin actual pack generations; no output base is added.

One process budget at64/128/256/512MiB admits conservative component windows:
runtime/control heap4MiB; platform/allocator overhead8MiB; native SQLite B/4;
CAS/read/publish/maintenance scratch4MiB; evaluator frame/control heap4MiB when
entered; explicitly bounded worker stacks/queues/payload slots; indivisible
values separately charged before fallible allocation (at most B/8).
Windows are coarse reservations, not per-object ownership or measured malloc
sizes. Their lifetime must enclose the actual owning object, including teardown.
Count all Rust requested allocations independently; native SQLite hard heap
limit enforces its window, while actual SQLite current/high-water and RSS are
reported separately. Allocator/stack overhead is checked against the declared
headroom on tested hosts; this is not a universal OS allocator theorem.

Admission rejects atomically before operation allocations and publication.
RAII releases reservations on success/error/cancel. Test retained byte buffers,
borrowed guards, concurrent contention, last release and retry in the SAME process.
SQLite resource errors must leave no partial AC result and permit a clean retry.
Bound policy/source/control input reads before allocating proportional buffers;
bound directory entries during scanning, not only after collecting them.

Qualification before performance:

- Independent reservation model with >=10k seeded schedules and real contention;
  overflow/oversize/exhaustion fail closed, peak charged <=B, final reservations
  equal baseline, retained objects keep their reservation until last owner exits.
- Re-execute existing c3 correctness/recovery/reader/GC proof against the new
  composed path. Historical source IDs and exact-hit SQL authorizer must agree.
- Integrated cancellation/failure/late completion and CAS I/O, including original
  subscriber and all subscribers,1/4/8/16 workers,1/2/4/16/64 subscribers; >=10k
  deterministic small schedules per host, independent result/producer-count
  oracle. All-cancel cleanup p99<=1s, no leaked leases or late publication.
- Pressure at each RAM profile, atomic boundary/oversize, native heap exhaustion,
  error then valid work without process restart; no generic OOM/abort accepted.
- Same-process repeated work and live readers during revoke/relocate/GC; verify
  real pack bytes and release after close/death, not just ledger counters.

After qualification, paired serial-host O3/fat-LTO/native-CPU timings compare
the SAME implementation with enforced admission versus a diagnostic observe-only
control; latter is never eligible for adoption. Five rotating blocks, exact hit
and actual miss,1k/10k chain,64/128/256/512MiB, record all observations and RSS.
Control and candidate results/IDs agree; report entire cost, including admission,
native limits, open/close and teardown. No post-hoc removal of slow samples.

Stop after this finite ownership/admission proof and document its boundaries.
It does NOT inherit1M→100M qualification for new256-bit CAS schema, or establish
general language/action-process memory accounting. Existing unchanged P05 scale
evidence is linked by source hash; affected composition scale remains an explicit
next bridge. Full G2/G0 is not a consequence of this bounded slice alone.

Pre-performance clarification after source/timer review: loop cleanup plus join
does not time intermediate result/late-probe bookkeeping. Retain that metric,
and additionally require p99<=1s for **total native request duration through all
resource destruction**, a conservative upper bound on cancel cleanup. Run1000
all-cancel requests per host (25 blocks x2 I/O shapes x4 worker counts x5
subscriber counts) on unchanged b4. All four original memory profiles and10k
integrated schedules remain required; no acceptance threshold is relaxed.
