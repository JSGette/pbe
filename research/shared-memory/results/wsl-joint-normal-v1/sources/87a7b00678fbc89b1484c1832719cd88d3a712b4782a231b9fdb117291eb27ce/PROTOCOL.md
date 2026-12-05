# Joint record/SQLite admission — registered before implementation

Continue RFC v0.10 on Windows x86_64/NTFS and WSL2 x86_64/ext4; Mac/ARM remain
deferred. Preserve O3/fat LTO/native CPU/C optimization and all earlier receipts.

Add opt-in consumer/census common-memory-budget plus sqlite-memory-budget. Existing
memory-budget remains the record-domain cap. Reserve both disjoint partitions
from one existing ByteBudget authority before opening SQLite; lend the record
partition via the existing sub-budget contract. Require positive partitions and
checked sum <= common limit. SQLite receives its built-in process-global hard
heap limit; force MEMSTATUS and no external page-cache pool before initialization.
Only this standalone executable owns the SQLite runtime. No allocator replacement,
dynamic borrowing, process RSS guarantee or producer-wide accounting is claimed.

Install the limit before opening any database. Verify queried hard limit, counters,
bounded SQLite highwater and zero current bytes after close; preserve cleanup
evidence on SQL/open/record/output/integrity errors. Restore prior SQLite limits
and release root credits only after owners close. Reject unsupported commands or
partial/overflow/invalid budget arguments before opening a store. A 64KiB minimum
SQLite partition excludes trivially unusable runtime initialization limits.

Acceptance:
- Focused unit proofs for checked partition sums, shared authority and late child
  release; real SQLite limit behavior is tested in fresh processes, not concurrent
  unit tests that mutate a global runtime.
- Existing 35-group correctness/lifetime suite: legacy normal, joint projected
  normal, joint projected probe per OS (210 groups), including kill/recovery and
  4 producers/8 collectors. All old protocols/oracles remain unchanged.
- 1k/5k/10k real graph consume/census/output parity; reuse authenticated immutable
  fixture manifests/oracle receipts and copies of retained stores. Predeclared
  partitions: 1k total=4MiB/record=2MiB/SQLite=2MiB; 5k total=8/record=4/SQLite=4;
  10k total=12/record=8/SQLite=4. Also exercise 10k total=10/record=8/SQLite=2 as
  an explicitly exploratory tighter split; failure is recorded, not retuned away.
- Force SQLite OOM during open and during a query; malformed/overflow flags,
  record denial, corruption and output errors; leases recover and original store
  remains usable after failed calls. Observe hard cap with memory-status API;
  keep diagnostic allocation-traffic gate for admitted Rust loads.
- Ten alternating legacy/joint pairs per OS on the same 1k normal executable,
  same 8MiB record cap and 128KiB cache target; joint adds a 2MiB SQLite partition
  under total=10MiB. Measure complete consumers, CPU/OS highwater and independent
  SQLite counters. Run Windows then WSL serially, no other tests/builds overlap.
- Audit immutable sources, raw outcomes, root release/cap counters and paired
  results. Publish full report, closure/replay, RFC amendment and journal to the
  authorized PoC branch. Stop this increment after those checks/publication.

Root partition peak is reserved capacity, not actual simultaneous allocation.
Record peak and SQLite peak are separate highwaters; their sum is an upper bound,
not an observed simultaneous peak. Allocator metadata, control/runtime/stacks,
producer, process/worker scheduling and larger-than-resident graphs remain open.
Official API conditions reviewed: https://www.sqlite.org/c3ref/hard_heap_limit64.html
Hard heap enforcement requires memory status/default heap-backed page cache;
the shipped bundled SQLite and this single-runtime CLI are the qualified scope.
