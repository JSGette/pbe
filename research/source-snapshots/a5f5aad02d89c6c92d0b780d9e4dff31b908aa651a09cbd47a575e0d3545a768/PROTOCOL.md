# Registered local diagnostic campaign, 2026-12-05

This protocol is recorded before measurements. It is a **screening campaign**,
not a replacement for the RFC's M0 gates or its large stress matrix. Windows
x86_64 and WSL2 Linux x86_64 are the currently authorized hosts. ARM/macOS are
deferred by the user. WSL is not independent hardware and not native Linux.

All P00–P16 ideas receive a runnable diagnostic, an explicit result, and a
qualification decision. A passing small fixture cannot establish a full gate.
Measurements of Python orchestration are never extrapolated to a native engine.
Reference alternatives remain selected unless the integrated RFC gate passes.

## Fixed procedure

* Correctness suite before timing; deterministic seeds 0–9999 for conditional
  invalidation and 0–999 for persistent-map edits; retain every failed attempt.
* Windows then WSL, serial performance runs. No claim of an idle dedicated host.
* Five paired samples per comparison, order alternated. Report individual values,
  median, min/max; no significance, speedup promotion, or p99 claim with n=5.
* Cold means fresh process/application cache; **OS cache is not dropped**.
* Wall uses perf_counter_ns, CPU process_time_ns; sampled RSS is explicitly a
  lower bound. Native OS high-water mark is recorded when available. Worker CPU
  is separate from controller CPU. No PSS-based credit for uncharged bytes.
* Scratch databases are disposable. Raw JSON, commands, outputs, software versions,
  hashes, environment and journal are retained in the branch. Unexpected failure
  ends that case, not the whole campaign; fix and rerun creates another result.

## Diagnostic matrix and scope limits

| Idea | Fixed local experiment | Not established by this experiment |
|---|---|---|
| P00 | timer calibration 5×100 ms; 1k/100k typed events, exporter disabled vs protobuf journal | 10M events, distributed process accounting, native OTel overhead |
| P01 | canonical persistent map vs dictionary; 1k/10k keys; 100 edits, 100 snapshots; 1k seeded edits | 10M inventory, 1k snapshots, integrated VFS |
| P02 | private copies, traversal rejection, case/Unicode/long-name and symlink capabilities | race-safe handles, hostile reparse/ABA, watch overflow |
| P03 | SQLite WAL/FULL vs RocksDB WAL/sync, same 10k × 128B records, 100-record batches, 10k random reads | pack lifecycle, 100M inventory, power-loss parity and full-disk behavior |
| P04 | 100k-dependency chain plus 100k unrelated records, fresh-process exact lookup; SQL authorizer/source trap; revoke/context/corrupt/lease-GC | 1M/100M scale, 10k concurrent GC schedules |
| P05 | iterative disk queue on 100k chain, 10k fan-in, 10k waiters; nested byte leases | full typed evaluator, 1M waiters, 512MiB integrated cap/fairness |
| P06 | 10k edits with selector, absence, glob, environment; producer+consumer cost | actual Starlark dependency capture and 10-view speedup |
| P07 | real child action finishes before blocked unrelated discovery; separate 0.1s+0.1s barrier/overlap timings | Bazel/Skymeld-equivalent 1s fixture, 100k actions |
| P08 | concurrent subscribers share subprocess by full identity, cancel initiator, different env; last cancel cleanup | OS job/process-group descendants, REAPI cross-client compatibility |
| P09 | real starlark-rust 0.14.3 vs Bazel 9.3.3 common expressions; explicit provider projection/rejection | generic provider closure, depsets/runfiles/aspects/real Go |
| P10 | real OTLP protobuf/SDK; required durable events with sampled traces off; local HTTP 503→200 | 100M event flood, complete BEP/profile bridge/16MiB shared cap |
| P11 | unmodified Bazel filegroup and custom emit fixture, fresh invocation and edit | executing filegroup in a PBE rule engine or Datadog/Go reuse |
| P12 | compose map, immutable store, exact lease, telemetry record and restart | combined native engine, 10 views, fault/telemetry chaos |
| P13 | native contiguous compact states vs boxed states, 100k records | scheduler comparison with tuned Tokio, million parked disk continuations |
| P14 | native checked packed codec vs serde_json, 10k records, 10k malformed buffers | full process +2% win, Miri/sanitizers, SIMD and allocator alternatives |
| P15 | hand-encoded narrow OTLP subset vs official generated protobuf, same 1k records, official decode | BEP/REAPI/unknown-shape parity, integrated transport win |
| P16 | append immutable payload + atomic catalog, reopen/checksum/torn manifest fault | SQLite-level transactions, operational state, concurrent GC and power loss |

## Decisions

Any semantic mismatch, unsupported required capability, absent full-cost comparison
or missing scale/fault case prevents promotion. Record `diagnostic_pass`,
`diagnostic_fail` or `blocked` per experiment. **M0 remains incomplete** until the
original gates pass. This is a scope statement, not a lowered acceptance threshold.

The provider projection, scheduler and append catalog are research models. They
must be named as such in reports; only the separately built Rust, RocksDB,
SQLite, OpenTelemetry and Bazel probes exercise those real implementations.

## Amendment A, after Windows v1, before retries/WSL

Windows v1 retained two failed cases: P09 incorrectly assumed lambda was rejected;
P16 attempted fsync on a read-only descriptor, unsupported on Windows. P09 now
compares a lambda application and both negative expressions against the real Bazel
oracle; the expectation is not silently discarded. P16 fsync uses the same writable
descriptor that publishes bytes. Retry only P09/P16 on Windows in `windows-v2`;
all other v1 results remain authoritative. WSL v1 uses the corrected sources.
No timing threshold or experiment size changed. Source/protocol hashes identify
the precise revision of each result. A shell-quoting failure during diagnosis is
also retained in the action journal.
