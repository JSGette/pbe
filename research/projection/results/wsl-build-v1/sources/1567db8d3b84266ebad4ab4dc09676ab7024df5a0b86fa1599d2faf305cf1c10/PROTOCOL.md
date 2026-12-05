# Native filegroup vertical slice — protocol before execution

This continues M0 in the existing PoC branch. It is an executable native slice,
not a full Bazel implementation. User-authorized outcome: Rust producer commits
the complete **declared DefaultInfo/filegroup closure**, exits, then a different
Rust process consumes it with the original source workspace unavailable.

## Admission and semantic oracle

Run the same unmodified root-package BUILD.bazel through Bazel 9.3.3 and the
starlark-rust 0.14.3 adapter. Admit only filegroup(name, srcs, data), source files
and references to admitted filegroups in that package. Reject load/glob/select,
other attributes/rules, external repositories, generated artifacts, symlinks,
unsafe paths and missing/cyclic dependencies. Capture declarations using a small
Starlark prelude; native Rust evaluates the rule semantics. This is a finite
compatibility implementation, not execution of Bazel's Java rule in Rust.

Compare a real Bazel aspect's DefaultInfo: files and runfiles iteration order,
deduplication, source artifact owner/path, and singleton executable. Preserve
artifact contents, stable IDs, provider identity, ordered depsets, definition
bytes, runtime schema/configuration and dependencies. Coverage's
InstrumentedFilesInfo and internal OutputGroupInfo are explicitly outside this
DefaultInfo interface; no all-provider closure claim is made. Pin runfiles
configuration flags after observing their exact upstream spelling/defaults.

## Persistence and lifetime

SQLite WAL/FULL, no mmap, bounded 8MiB page cache; one atomic publication.
Indexed inbound references for all GC checks. Content identity uses tagged SHA256
and canonical serialization. Exact lookup atomically admits and pins the root,
checks its checksum, and must not read the edges table. Late hydration is measured
separately and is allowed to read referenced records.

Each lease has an exclusive OS file lock acquired **before** its durable row.
Recovery holds the SQLite writer transaction and reaps only leases whose lock can
be acquired; a live lock prevents collection. No PID-only identity or expiration
heuristic. Missing/invalid lock files fail closed. Cooperative local filesystems
only; no hostile same-user confinement or network filesystem claim.

## Required correctness evidence on Windows and WSL

- Multi-file, singleton, empty, nested and diamond filegroups, srcs/data runfiles.
- Kill producer; move its owned source workspace to a quarantined path; a fresh
  consumer receives only store/context/label and materializes identical contents.
- Old/new immutable contexts across edits and unchanged-content identity.
- Explicit rejection corpus, corrupt root/blob, revoked binding, wrong context.
- Live consumer lease + unbind + GC preserves closure. Kill consumer then recovery
  releases its stale lease and GC collects the orphan closure. Concurrent other
  live owner remains protected; repeat with a subsequent new owner.
- Actual process death at record/edge/binding precommit and after durable commit.
- SQL authorizer denies graph traversal/writes outside pin registration during
  exact lookup. Source availability is independently removed. Native source IO
  counters are reported, with syscall-trace availability stated separately.

## Measurements, fixed before running

After correctness passes, ten complete fresh producer→fresh consumer runs per OS,
serial Windows then WSL, on a fixed 1,000-file nested filegroup workload. Include
ingest, Starlark evaluation, hashing, SQL publication, acquisition, hydration,
materialization, lease release and process startup/exit. Report stage/whole wall,
OS CPU and native process high-water memory where available; no Python-model
timings are substituted. Compare outputs with the real oracle before timing.

Additionally 50 fresh-process exact acquisitions and 50 same-process acquisitions
on the same sealed store. Separate DB open, lookup+pin, integrity, lease release
and late hydration. OS cache is not dropped. Empirical quantiles and raw samples
are descriptive; no overall M0 latency/scale qualification from 1,000 files.
Collector telemetry and a general scheduler remain outside this slice.

Keep failed attempts and exact source/binary/input hashes. Publish implementation,
closure ledger, full results and an updated report in the existing PoC branch.
