# P03 through P05 continuation

Authorized 2026-12-05 after RFC v0.19. Windows x86_64 and WSL x86_64 on
E: NVMe; native Mac/ARM remains owner-deferred. This is disposable M0 research.

Acceptance is the original RFC v0.4 P03/P04/P05 matrix and gates, not a new
smaller definition. Negative performance results may support an ADR but do
not become a passing gate. Existing evidence is reused with exact references.

1. P03: native SQLite WITHOUT ROWID/WAL/FULL and RocksDB column families,
   identical append-only pack codec, atomic publication and sync boundaries.
   Inspect every allocation domain and OS RSS; do not call equal cache sizes
   equal total memory. Exercise ingest, reads, online updates, waits, cursor,
   delete/reclaim/compact/recovery and quota/corruption/fault cases; scale to
   1M/10M/100M; record physical I/O separately from logical bytes.
2. P04: reuse existing Store, lease and group safety evidence; add missing
   large/chunked, relocation, cold-cache and admission cases. Keep unavailable
   privileged cold-cache operations explicitly unqualified rather than
   relabeling fresh process or cache-pressure runs as cold OS cache.
3. P05: actual minimal typed synthetic evaluator, iterative persisted frames,
   waits, shared tickets/fencing/cancellation/cycle handling, independent
   oracle and finite safety model. Run required sparse and demanded scales,
   memory windows, contention/fairness and failure cases. Count hidden owners.
4. Publish receipts, report, ADR-002 decision and RFC amendment to the same
   PoC branch, with a criterion-by-criterion passed/failed/blocked ledger.

All commands use research/harness/run_logged.py; raw evidence is immutable.
Source edits receive hash notes. New dependencies are isolated from the
previous native crate so earlier compiled source identities stay valid.
RocksDB is built from pinned source with the same host tuning as SQLite;
prebuilt Python wheels cannot substantiate the requested compiler flags.
No output base, persistent artifact tree, disabled local CAS or AC is added.

Implementation and infrastructure discovery precede a frozen detailed timing
protocol. Correctness/fault proofs run before each measured candidate.
