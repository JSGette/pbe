# Projected context, typed depsets and SQLite observation

Registered before implementation. Continue the native slice on Windows x86_64
and WSL x86_64 with the existing O3/fat-LTO/native CPU/C optimization profile.
Keep the ordinary full-record path as a control and all earlier receipts intact.

Add an opt-in `--project-records` consumer/census mode. Context retains only its
schema/module/configuration and a count of source-map entries; the source map
is fully parsed as string pairs without retaining them. Full raw payload and
canonical refs are still hashed before decoding. Missing/duplicate required
fields, non-string map values, malformed JSON and corruption must fail closed.
Escaped/Unicode source names must remain supported. There is no source read.

Use a typed depset decoder: validate 64-lowercase-hex IDs before allocating their
owned strings; retain ordered IDs and preserve the original provider semantics.
Control and projected cache views never share one cache instance. Avoid a store
schema or producer change. The exact-acquisition gateway remains unchanged.

Predeclare reservation models for the specialized path: context uses 6*D+2*R+4096,
depset uses 8*D+2*R+4096 (D/R are encoded data/ref lengths). Canonical refs are
validated directly from their fixed-width encoded bytes, with no JSON scratch.
For context, source pairs are discarded and bounded header strings retained.
For depsets, every retained item needs at least 64 encoded payload bytes; use
explicit geometric Vec growth. The models include input buffers, retained data,
growth traffic, serde string scratch and fixed overhead. Review the pinned serde
reader and document the derivation/limits; keep the allocator traffic gate on
the diagnostic build. These remain implementation-specific bounds with finite
validation, not a general allocator proof or a process RSS guarantee.

Observe SQLite separately using memory_used/highwater and per-connection cache,
schema and statement counters. Record before-close and after-close values on
success and errors. Do not add independent peak values as if simultaneous, or
claim this instrumentation enforces a shared Rust/SQLite budget.

Acceptance:
- Focused parser tests cover canonical refs, skipped string types/escapes,
  required/duplicate fields, ID validation, stable order and Vec growth.
- Run the existing 35 groups in full/projected modes on normal/probe O3 builds
  per OS; preserve oracle, admission, corruption, kill/recovery and GC behavior.
- Native 1k/5k/10k-source graphs: real Bazel oracle, quarantine, full output parity;
  preserve the 5k full/8MiB rejection and require projected consume/census at 8MiB.
  A 64MiB full control permits paired output comparison at larger sizes.
- Adversarial projected records: growth boundaries, Unicode/escaped long source
  fields, malformed or duplicate context fields, short/non-hex/escaped valid IDs,
  noncanonical refs and corruption of discarded source-map data.
- After correctness, 10 alternating full-vs-projected pairs on the same 1k graph,
  same normal O3 binary, same 8MiB/128KiB limits and output protocol per OS. Run
  Windows then WSL serially, with no builds/checks overlapping timing. Report
  wall/CPU/OS highwater, decoded charge, traffic (diagnostic-only) and SQLite
  memory separately. No Bazel speedup claim or statistical qualification.
- Audit and publish complete evidence, report, RFC and action journal to the
  existing authorized PoC branch. Stop this increment at that acceptance.

SQLite common admission, allocator internals/control/producer/runtime memory,
general restoration, scheduler and larger-than-resident native graphs remain
open; Mac/ARM remain deferred. Official SQLite API docs were reviewed before
implementation: [memory counters](https://www.sqlite.org/c3ref/memory_highwater.html),
[connection counters](https://www.sqlite.org/c3ref/c_dbstatus_options.html).
