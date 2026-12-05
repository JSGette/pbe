# Native accounting continuation — registered before implementation

Continue the existing native filegroup slice, without replacing its historical
receipts. Current acceptance: an explicit decoded-record/scratch/cache byte domain,
reservation before read/decode, eviction, and concurrent ownership traces on
Windows x86_64 / WSL x86_64. This is not a total-RSS or full-M0 qualification.

Reuse SkyWalker ByteBudget semantics: try-acquire before work, same-root child
budgets, closed-parent admission denial, delayed parent credit while children
still own buffers, atomic check/change notification and idempotent close. Tests
must exercise counterexamples and real concurrent users, not only counters that
mirror implementation. A denied consumer request must return without deadlock or
a leaked durable root lease. There is no scheduling fairness promise.

Implement a bounded consumer over the same immutable record/schema and SQLite
store. Account owned typed decoded records using actual String/Vec capacities and
fixed struct sizes. Avoid opaque serde_json::Value/BTreeMap retained allocations.
Reserve a conservative read/decode workspace from encoded lengths before loading
the SQL BLOBs; include payload/ref staging, serde scratch, decoded buffers and Arc
storage. Validate measured owned capacity against reservation and report any
excess as failure. The reservation model is implementation-specific, not an
allocator/RSS proof. SQLite C allocations, library caches, thread stacks, observer
and small control/diagnostic/path objects are separate outside-domain costs.

Keep a fixed-slot cache; evict only records without external live handles. A
separate resident-cache target may be exceeded by pinned active records, but
total admitted domain capacity cannot exceed the root budget. Stream provider
manifest/materialized contents rather than building another full provider JSON
tree. Report encoded bytes, owned decoded capacity by kind, cache hits/misses,
evictions, reserved peak, final live bytes and OS CPU/high-water memory.

Correctness before performance:
- Prior semantic oracle, source trap, corruption and process-death tests continue.
- Bounded consumer output/provider and materialized bytes match the existing
  consumer and real Bazel oracle for the same fixture.
- Small insufficient budget fails promptly, with zero retained root leases.
- Tiny resident cache produces evictions without changing ordered semantics.
- Concurrent admission cannot oversubscribe root; failed admission allocates no
  record payload. A child holding data prevents early parent credit return.
- Simultaneous independent producers, consumers and GC preserve pinned roots;
  kill selected consumers, retain other owners, then collect after final release.
- Cancellation/error drops all admitted records before returning their credit.

Measurement: same deterministic 1,000-file/256KB/2,000-output-file workload as the
native slice. After correctness, 10 paired existing vs bounded fresh consumers
per OS on a sealed store, alternating order, then Windows before WSL serially.
Use an 8MiB record domain and 128KiB resident target (adjust only if a documented
failure proves the conservative reservation cannot admit this fixture; retain
the failed attempt). Also compare manifests/digests and retain raw commands.
OS caches remain warm/unspecified. Full process wall includes startup, output,
lease lifecycle, ACK and shutdown; CPU/peak/observer collected by existing Runner.
Quantiles descriptive; no speedup or total-memory gate from these finite runs.

Publish implementation, the extended closure ledger, all failures and results,
updated RFC and report to the existing authorized PoC branch. Mac/ARM remain
deferred. Stop this increment after the above acceptance is demonstrated and
remaining accounting domains are explicitly listed.

Pre-measurement ownership refinement: decoded Data uses a separate Box so both
its inline storage and owned buffers are destroyed before its lease field returns
credit. Arc/lease control blocks are explicitly outside this domain; they are
not counted as freed while Arc's destructor is still running. Fixed cache slots
remain charged. This supersedes the earlier Arc-storage allowance wording.

User steering after baseline pairs: use O3 and compiler optimizations. Retain the
completed release-profile campaign as control. Add a separate perf profile with
explicit opt-level3, fat LTO, codegen-units1, no incremental/debuginfo, panic abort,
and target-cpu=native. Native C: MSVC /O2 /Ob3 /arch:AVX2; GCC -O3 -march=native
-mtune=native. These are host-tuned binaries. Do not mix mutually exclusive flags
or unsafe floating-point assumptions. Verify exact build args and toolchain,
repeat35 correctness groups per OS, then10 paired consumers per OS with the same
8MiB/128KiB model and alternating order. No native test/performance overlap with
builds. Normal Result-based error cleanup must still pass with panic=abort.
