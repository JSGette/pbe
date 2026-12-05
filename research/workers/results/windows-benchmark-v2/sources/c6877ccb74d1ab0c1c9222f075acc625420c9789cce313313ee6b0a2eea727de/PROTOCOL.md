# Preregistered finite worker admission experiment

Date: 2026-12-05. Parent: shared-memory v0.11, commit ed81d7a645c8dc319ab4cdf79a16bb72aebf077ace73158b309873ab0c3e4d97.

Implement one native supervisor for a finite FIFO of trusted `pbe-slice`
consume-bounded processes. Reuse the existing SkyWalker-derived ByteBudget.
Reserve R+S bytes before spawning each child; pass exactly R, S and R+S to its
existing common-domain CLI. Return credit only after OS wait confirms child exit,
including kill/cancellation. A failed spawn returns its unused reservation.
No stdout message, PID disappearance, or timeout alone can return credit.

Uniform per-worker partitions, finite request <=1MiB and 1..1024 jobs. Validate
overflow, fit, timeout, unique fresh output paths and known request fields before
spawning. Logs are private files, not potentially blocked output pipes. Fail fast:
stop admission on first child failure, timeout or cancellation, then kill and reap
all active children. Emit monotonic lifecycle events and final budget counters.
Child leases from the durable store recover through the existing GC mechanism.

The cap is aggregate reserved record/SQLite capacity of this supervisor's live
children. It excludes parent/control/queue/log metadata, unaccounted child runtime,
system allocator overhead and OS caches. It is not RSS, a host-wide quota, a DAG
scheduler, dynamic borrowing, arbitrary commands, or a security sandbox. Workers
are the pinned trusted leaf executable. Abrupt supervisor termination, descendant
process containment and multiple independent supervisors sharing one cap are
explicitly outside this experiment. No cleanup guarantee is claimed on abort or
host failure. The selected perf profile uses panic=abort.

Acceptance on Windows x86_64/NTFS and WSL2 x86_64/ext4:

- Native unit tests retain ByteBudget ownership/overflow/concurrency tests and add
  supervisor request validation. Build O3/fat LTO/one codegen unit/native CPU.
  Reuse immutable normal shared-memory v2 worker binaries, never probe for timing.
- Real 1k source graph, existing Bazel 9.3.3 oracle and hashes; private SQLite
  backup; each successful job materializes and fsyncs 2k files, verifies every byte
  and provider. R=2MiB, S=2MiB. Four jobs under total=4/8/16MiB must complete with
  respective maximum live workers 1/2/4, no oversubscription, no early release,
  and zero final parent/child accounting. Include nonmultiple total=10MiB.
- Invalid requests: zero/overflow/too-small total, bad SQLite/record partitions,
  zero timeout, empty/duplicate jobs, unknown fields, oversized input and an
  existing output. They must launch no worker. Preserve every negative receipt.
- Controlled failures: spawn failure, child nonzero exit, timeout, cancellation,
  and externally killed owned child. No post-failure admission; every started
  direct child reaped. Cancellation/kill use actual emitted spawn identity, not
  guessed process IDs. Then GC, zero durable leases and successful replay.
- Causal admission test uses observed event transitions and actual worker logs.
  Parent reserved bytes always equal unreaped workers' reservations at event
  boundaries (except explicit pre-spawn admission); release follows reap.
- Performance only after correctness: five rotations of total=4/8/16MiB, four
  jobs per batch (15 batches/60 jobs per host). Serial Windows then WSL, no builds
  or checks overlapping timing. Report batch wall and aggregate completed-child
  native time; do not call the latter CPU. No RSS polling during timing. Compare
  concurrency throughput at an explicitly increasing domain cap, not speed at
  constant total memory. Retain all runs; descriptive statistics, no general
  engine-speed or optimal scheduling claim.

Publish implementation, source/binary/protocol hashes, raw lifecycle and child
logs, independent audit, report, replay and RFC amendment on the authorized PoC
branch. This increment stops at qualified finite worker admission; M0/G0-G6 and
the deferred Mac/ARM requirements remain open.
