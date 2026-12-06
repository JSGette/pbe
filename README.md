# PBE — Phase-free Build Engine

Architecture and research proposals are developed on dedicated branches before implementation.

## M0 research branch — 2026-12-05

- [CAS256 through100M records and million-node graphs](research/cas-scale/REPORT.md), [replay](research/cas-scale/REPLAY.md)
- [Shared RAM admission: ownership, cancellation and measured overhead](research/budget/REPORT.md), [replay](research/budget/REPLAY.md)
- [P03 full-read gate: performance, memory and recovery](research/p03-gate/REPORT.md), [M0 closure plan](research/m0-closure/PLAN.md)
- [Canonical namespace decoder: performance, memory and differential proof (Russian)](research/namespace-lookup/REPORT.md), [replay](research/namespace-lookup/REPLAY.md)
- [Broad n6a/n11a format comparison through 10M entries (Russian)](research/namespace-format/REPORT.md), [replay](research/namespace-format/REPLAY.md)
- [Complete-component prefix validation: correctness, timing and memory](research/namespace-prefix/REPORT.md), [replay](research/namespace-prefix/REPLAY.md)
- [Namespace decode and allocation-free name validation (Russian)](research/namespace-decode/REPORT.md), [replay](research/namespace-decode/REPLAY.md)
- [Namespace reference pages: deep edits, point reads, memory and GC (Russian)](research/namespace-refs/REPORT.md), [replay](research/namespace-refs/REPLAY.md)
- [Bounded WAL checkpoint policies: timing, memory, quota and recovery (Russian)](research/checkpoint/REPORT.md), [replay](research/checkpoint/REPLAY.md)
- [Adapted RFC v0.37, including pinned SkyWalker audit](docs/architecture/RFC-001.md)
- [Namespace codecs and latency tails: complete Windows/WSL study (Russian)](research/namespace-layout/REPORT.md), [replay](research/namespace-layout/REPLAY.md)
- [Grouped namespace edits and compatible CAS identity: paired performance, memory and garbage (Russian)](research/namespace-opt/REPORT.md), [replay](research/namespace-opt/REPLAY.md)
- [Canonical paged namespace to10M entries: sparse edits, seek, retention and deep-path limits (Russian)](research/namespace/REPORT.md), [replay](research/namespace/REPLAY.md)
- [Batched source ingress and atomic CAS edits: coherence limits, paired tuning and memory costs (Russian)](research/capture/REPORT.md), [replay](research/capture/REPLAY.md)
- [Sealed source snapshots and real actions in shared CAS: correctness, local AC and capture costs (Russian)](research/execution/REPORT.md), [replay](research/execution/REPLAY.md)
- [Shared CAS / local AC / evaluator composition: correctness, quotas and exact-hit benchmarks (Russian)](research/composition/REPORT.md), [replay](research/composition/REPLAY.md)
- [Bounded pack retention: quota, resumable relocation, crash recovery and measured costs (Russian)](research/quota/REPORT.md), [replay](research/quota/REPLAY.md)
- [P04 read path: physical layout, local reader guard, WAL/GC tradeoff (Russian)](research/readpath/REPORT.md), [replay](research/readpath/REPLAY.md)
- [P03–P05 native storage/evaluator campaign, negative results and decisions (Russian)](research/g2suite/REPORT.md)
- [P03–P05 acceptance ledger](research/g2suite/ACCEPTANCE.md), [ADR-002](research/g2suite/ADR-002.md), [replay](research/g2suite/REPLAY.md)
- [M0 acceptance gates and remaining work (Russian)](research/M0-GATES.md)
- [Distinct-root pin groups: full lifecycle gain and first-result cost (Russian)](research/multipin/REPORT.md)
- [One-root read session: GC/recovery tests and first/batch latency (Russian)](research/session/REPORT.md)
- [Exact lookup: lease sync and SQLite commit cost, controlled Windows/WSL diagnosis (Russian)](research/lease-cost/REPORT.md)
- [Native exact lookup: 1M depth and 100M unrelated records on SSD E (Russian)](research/g2/REPORT.md)
- [CAS source Merkle snapshots, source-free execution and measured costs (Russian)](research/trees/REPORT.md)
- [CAS-native executable DAG, default local AC and checkpoints (Russian)](research/actions/REPORT.md)
- [Supervisor-death containment, fenced replay and cost (Russian)](research/recovery/REPORT.md)
- [Aggregate worker admission, recovery and throughput (Russian)](research/workers/REPORT.md)
- [Shared record/SQLite budget, OOM recovery and cost (Russian)](research/shared-memory/REPORT.md)
- [PBE versus Bazel: time and process memory (Russian)](research/bazel-comparison/REPORT.md)
- [Projected records, SQLite memory and 10,000-source validation (Russian)](research/projection/REPORT.md)
- [Allocator-observed decoding and 5,000-source validation (Russian)](research/allocations/REPORT.md)
- [Decoded ByteBudget, concurrent GC and O3/LTO results (Russian)](research/accounting/REPORT.md)
- [Native Rust filegroup slice: full cost and crash recovery (Russian)](research/slice/REPORT.md)
- [Native closure ledger](research/slice/CLOSURE.md) and [replay](research/slice/REPLAY.md)
- [Full research report (Russian)](research/REPORT.md)
- [P00–P16 diagnostic results and raw evidence](research/results/)
- [Protocols](research/PROTOCOL.md), [supplemental faults/scale](research/SUPPLEMENT-PROTOCOL.md), [replay](research/REPLAY.md)
- [Per-action journal](research/activity/README.md)
- [Partial Bazel conformance lock](conformance/bazel-9.3.3.lock.json)

This branch contains experimental probes, reference models and a finite native
filegroup producer/consumer slice verified against Bazel on Windows and WSL. A diagnostic pass
does not qualify M0 or establish Bazel compatibility. Full gates, scale gaps and
the owner's deferred Mac/ARM validation are explicitly tracked in the report.
