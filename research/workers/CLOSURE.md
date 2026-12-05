# Finite worker admission ledger

One native supervisor owns one existing ByteBudget root. Every admitted worker
holds a reservation of R+S before process creation. The supervisor constructs the
trusted consumer command itself, passing exactly R, S and R+S; caller-supplied
arbitrary command arguments cannot replace those limits. All jobs use the same
partition sizes. Available root capacity controls FIFO admission.

A reservation remains live while its direct child exists. A stdout completion
message cannot release it. Successful `try_wait`/`wait` precedes the `reaped`
event; dropping the reservation then precedes `released`. Failed launch returns
the reservation without a PID. On observed failure, timeout or cancellation,
admission stops, every active direct child is signalled, then every child is
waited. The error-path Drop guard also kills/waits; if wait cannot establish exit,
it deliberately retains the reservation rather than falsely reporting reusable
capacity. Normal completion requires zero used bytes and spawned=reaped.

The immutable worker is the normal O3 shared-memory v2 executable. It enforces
record and SQLite partitions locally, closes Store/record owners, restores its
SQLite hard limit and reports zero current charges. The root is an escrow of
capacity, not an allocator measuring simultaneous memory use. Separate child
peaks cannot be treated as an observed aggregate RSS peak.

Each request is at most 1MiB and 1024 jobs. Queue, request, logs, supervisor state,
Rust control/runtime allocations, child process stacks, allocator overhead and OS
caches are outside the accounting. The cap applies only to this supervisor's
trusted leaf children. There is no host-wide pool, untrusted executable sandbox,
descendant-process containment, dynamic repartitioning or persistent DAG queue.
Force-killing/aborting the supervisor can orphan children; no abrupt-parent-death
cleanup guarantee is made. The perf profile uses panic=abort. These are explicit
limits, not closed M0 requirements.

Cancellation is a caller-created file, observed at the next supervisor polling
boundary. Worker timeouts are checked using monotonic elapsed time. The polling
interval is 2ms; neither mechanism is a hard real-time deadline. No new job is
admitted after an observed stop condition. Previously admitted work may already
have produced private partial files; failures do not remove or publish those
files. Existing durable lease/GC recovery is exercised after interruption.

Duplicate-path preflight compares canonical parents and literal leaf names;
platform path aliases/case variants are not comprehensively normalized or tested.
The consumer's atomic fresh-directory creation remains the final collision check.
Qualification uses the distinct ordinary paths in the registered fixtures.

The first implementation duplicated the consumer's atomic output-directory
creation. Its two failed runs are preserved, with released permits and original
stderr, in [the amendment](OUTPUT-AMENDMENT.md). Only that duplicate creation was
removed. Worker binaries, budgets and acceptance criteria were unchanged.

An independent audit replays every lifecycle transition and capacity value,
matches parent/child raw logs and binary/source hashes, and checks host-local
second-read output digests against the saved Bazel oracle. The verifier's first
attempt incorrectly expected unbounded-consumer JSON fields; the journal keeps
that schema error. The corrected verifier checks the bounded consumer's on-disk
provider and files through separate output audit receipts.

Source/repository closure, executable-action graph, general scheduler, dynamic
borrowing, larger-than-resident native scale and aggregate process RSS are still
open. M0/G0-G6 are not promoted; Mac/ARM remain deferred by the owner.
