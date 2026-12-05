# P04 lease cost investigation

Preregistered 2026-12-05 before new cost measurements. Continue the
[100M exact-reader study](../g2/REPORT.md), which passed the structural checks
but missed the <=1 ms warm p95 proposal on WSL (all nine rows).

Observed: record read/integrity ~10 us, complete leased lookup ~2.2 ms,
release ~1.1 ms in the WSL 100M warm arm. Cause is not yet established.
Ranked mechanisms: (1) durable file and SQLite commit synchronization;
(2) lease file creation/locking/removal and other filesystem work;
(3) binding/record SQL or observer cost. Graph traversal is already excluded
by the exact SQL/API census, not merely inferred from timing.

## First discriminator: unchanged native binary

Use the immutable normal recovery build-v2 binary and copied G2 fixtures.
Small fixture: 2004 records / depth 1000 from the completed pilot. Large:
101,000,004 records / depth 1M from scale-v1. Windows scratch stays on E:;
WSL scratch stays on ext4 in E:\WSL\Ubuntu. Original fixtures must not be
opened for mutation. Copy, then compare streaming SHA-256; retain copies.

On WSL, run normal warm-100, strace warm-100, normal warm-100 for each
fixture. Record all stdout/stderr, exact argv, binary/source/protocol hashes,
root/census/integrity and durations. Trace fsync/fdatasync, open/close,
flock/fcntl, pwrite, unlink with fd-to-path annotations and syscall durations.
strace is diagnostic, not a threshold/performance result. Its durations
include tracing effects; report full process totals, including open/close
checkpoint operations, separately from native lookup/release timers.

If synchronization dominates, instrument operation boundaries in a separately
built research probe to separate begin/binding/create/lock/write/sync/insert/
integrity/commit/release. Compare with an uninstrumented control using the same
code and flags, on Windows and WSL. Do not silently change WAL/FULL, remove a
flush or weaken GC/lifetime to manufacture a passing result. Any deliberately
weakened durability arm must be named a diagnostic control, not a candidate.

Stop diagnostic exploration once evidence identifies the dominant operations.
Do not attribute the WSL-vs-Windows difference uniquely to hypervisor, ext4,
NTFS, hardware or host policy without a corresponding controlled experiment.
Native Linux, cold OS cache, power failure and P03/P05 remain separate work.

## Direct operation timers (registered before these measurements)

The initial syscall trace identified ~1 ms lease-file and WAL fsync calls.
Its first output was on /mnt/c and is retained as an observer-cost diagnostic;
reference small/large traces write on ext4/E. Now generate an isolated copy
of Store from pinned SHA a434f8ed... using exact-match timing wrappers only.
Publish every replacement and the generated hash. The original Store is not
edited. One O3/LTO/native-CPU binary supports instrumentation on/off; include
the unchanged recovery-v2 binary as a third control.

For each host and small/large copied fixture, run five blocks of all three
arms, rotating order original/control/probe by block. Each invocation performs
100 warm acquire/release pairs. Total 6,000 lookups in 60 timed processes.
Report per-block and pooled quantiles; sequential samples are not independent
host replications. Measure observer effect from probe/control and wrapper
effect from control/original; preserve differences, do not subtract them from
reported latency. No parallel builds, copying or integrity scans during timing.

Require equal expected root, 100 record reads and exact SQL census in all arms.
Require each enabled stage once per successful acquire/release and sum of
disjoint stages <= corresponding native elapsed time. Disabled stage maps
must be empty. A missing-context case per arm must fail; no silent hits.
Both hosts keep WAL/FULL, sync_all, mmap=0, 8 MiB Store cache and identical
lease/GC code. Post-run leases must be empty and foreign_key_check must pass.
Small and large traces/fixtures may be reused within this campaign; published
G2 input databases remain byte-identical and their recorded hashes are checked.
