# P04 read path: layout and lifetime, 2026-12-06

Status: protocol declared before new measurements. Windows and WSL on SSD E:;
existing native v9 O3/LTO baseline and immutable source receipts are retained.

## Stage A: isolate SQLite physical layout

Hypothesis: wide WITHOUT ROWID records cause extra page traffic for small-root
lookup and foreign-key validation. Compare unchanged native Store against the
same Store with a pre-created ROWID records table and a separate unique ID index.
`id TEXT PRIMARY KEY NOT NULL` preserves the old key/null constraints. All other
tables, SQL operations, WAL/FULL, cache=8MiB, mmap=0, canonical IDs, payload,
integrity checks, lease file sync, acquire/release transactions remain identical.
These are disposable fixtures; no migration of an existing cache is proposed.

Use the existing 64 x 1MiB chunks and identical root manifest. Independently
verify root identity and requested chunk SHA-256. Fresh-process measurements are
cache-uncontrolled, never renamed warm or cold. Randomize/counterbalance variant
order over five blocks, 0/1/3/64 requested chunks. Record root integrity, complete
acquire, release, open, full process wall/RSS/I/O and record-access census.
Copy the unchanged binary hash, scripts and protocol into each result directory.
Run the hosts serially. Preserve every result, including regressions.

Diagnostic follow-up may instrument SQLite cache misses/hits per operation, with
instrumentation reported separately from unmodified baseline timings. Determine
the dominant operation before designing a reader-lifetime candidate.

## Stop condition and qualification

Publish causal evidence, correctness regressions, timings, source hashes and
remaining gates. A ROWID layout result does not establish a final pack-backed CAS
schema or solve per-read durable lease overhead. Do not mark G2/M0 passed from
these isolated experiments. Further lifetime changes require their own protocol,
cross-process GC/crash correctness proof and memory/disk retention measurements
before their timing results are interpreted.
