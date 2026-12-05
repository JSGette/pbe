# G2 / P04 native exact lookup scale qualification

Preregistered 2026-12-05, before new measurements. This is a disposable
verification harness, not a new engine feature. Normative criteria remain
RFC-001 v0.4 §§15.8, P03–P05. G2 is not closed by P04 results alone.

## Fixed experiment

Reuse the immutable normal `pbe-slice` binaries from recovery build-v2 on
Windows and WSL. Verify their hashes and source receipts. Their Rust profile is
O3, fat LTO, one codegen unit, native CPU; SQLite C uses the recorded optimized
flags. No native source change is needed. The Python fixture generator is not
the measured engine and its throughput is not a P03 result.

Storage: Windows `E:\pbe-m0-20261205\g2`, NTFS on WD Blue SN570 NVMe;
WSL `/var/tmp/pbe-m0-20261205/g2`, ext4 in `E:\WSL\Ubuntu\ext4.vhdx`,
expanded with WSL's supported resize command to 512 GB. Both share the same
physical SSD. Run hosts serially. Never treat a DrvFS run as the ext4 arm.

Build native-schema immutable synthetic records using the exact native
record identity framing and SHA-256. A chain has 1M nodes, with small target
roots at depths 1, 1k and 1M. Each root also references a sealed synthetic
context. Add 10M, then 100M total unrelated 32-byte records (final inventory
101,000,004). Keep IDs, roots and the graph identical across hosts.
Fixture construction may stage/sort records on disk with a 256 MiB SQLite
cache; this is outside measurement, and not a bounded evaluator or write
throughput claim. WAL/FULL, foreign keys, native WITHOUT ROWID schema.

At each inventory, cycle depths for 100 fresh-process exact requests per
depth, then run one fresh process per depth with 100 warm requests. Preserve
every sample. Separately report store open, leased lookup, integrity, lease
release, native process duration, external completion, CPU and peak RSS.
The existing ACK observer runs after native timing. Primary metrics are
native lookup p50/p95/p99 (nearest rank) and exact access counters. Reuse the
existing observer without conflating external wall with uninstrumented wall.
No OS cache flush: process restart / OS cache uncontrolled, NOT cold-cache
qualification. Warm samples include the first lookup (conservative, explicit).

Assert the expected target digest, one immutable record read per request,
zero source access attempts, no SQL reads beyond records/bindings/leases,
and writes only to leases. SQL authorizer denies edge/other-table access.
These are complete API/SQL-path receipts, not an OS-wide filesystem trace.
Map freshness/dirty/refcount absence only within this finite exact path;
do not manufacture additional native counters.

For each depth run a separate recursive SQL edge-walk control outside timing
of exact hits and verify chain length. This control is not full semantic
validation or Java graph rehydration. Independently validate root identities,
sample unrelated identities, counts, SQLite quick_check and foreign keys.
Exercise missing context/label, revoked binding, missing root, corrupt payload,
wrong record type, and restored positive lookup. Fault mutations apply only
to the campaign-owned database and are restored before the next case.

Retain failures. A small pilot validates harness plumbing and is excluded
from qualification. No performance threshold is changed after results.
Warm p95 proposal remains <=1 ms; <=5 ms true cold lookup remains unqualified
without controlled OS cache. Depth independence, not process startup, is
the main structural claim. Failure of a proposal is reported as failure.

## Bounds and outstanding criteria

Require >=80 GiB free before 100M staging and >=8 GiB reserve during generation;
record unavailable resource arms rather than relabel them passing. Fixture
files stay on the selected SSD, source snapshots/receipts are published.
No destructive cleanup of earlier evidence. Do not mix fixture construction
or integrity scans with timing. Seed/import durations are preparation only.

Still separate: P03 lifecycle SQLite/RocksDB comparison, full memory/IO
accounting and store decision; P05 100M sparse inventory / 1M demanded
evaluator with cancellation/fairness; P04 large chunked values, cold OS-cache,
pack relocation and composition. Existing lease/GC schedules are reusable
only within their original documented scope. No whole-G2 or G0 promotion.
