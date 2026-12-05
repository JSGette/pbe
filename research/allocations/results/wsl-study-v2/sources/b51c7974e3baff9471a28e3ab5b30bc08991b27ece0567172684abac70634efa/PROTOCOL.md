# Allocator-observed decode continuation — registered before implementation

User continuation, Windows x86_64 and WSL x86_64 only. Keep the requested O3,
fat LTO, one codegen unit, native CPU and native C optimization flags. Preserve
all prior receipts. No new performance claim from an instrumented executable.

Add an opt-in `allocation-probe` Cargo feature. A forwarding System global
allocator counts successful Rust allocation requests in a non-allocating,
thread-local scope. Count the full new size of every successful realloc. Sum
all requests, including buffers freed during the scope: this is allocation
traffic, a conservative upper bound for simultaneously live *new requested
Rust payload bytes*, not an exact live peak, allocator footprint or RSS. This
choice avoids pointer headers, custom allocation layouts and lifetime tracking.
The measured path is synchronous; work offloaded to another thread would require
explicit propagation and is not qualified by this probe.

Begin after ByteBudget admission and before SQL payload extraction; include
Rust query wrappers, integrity checking, serde scratch, staging buffers, and
the retained Box<Data>. End before budget control allocations, shrink and cache
insertion. Compare measured traffic against the pre-admitted reservation for
each load. Preserve metrics on decode failures and retain cleanup assertions.
Normal builds have no allocator probe or traffic gate. Allocator optimizations
can elide/merge calls, so results apply to the pinned compiled implementation.

Acceptance before publication:
- Test allocator forwarding, alignment, zeroed allocation, successful realloc,
  cumulative rather than live counting, thread isolation, nested-scope denial,
  scope drop/reuse, and overflow detection without panicking in allocator hooks.
- Repeat the existing 35 black-box groups on each OS with the probe and without
  it; include error/kill/GC ownership cases. Keep unique source/binary snapshots.
- Exercise all 11 record families and adversarial decoder shapes: empty strings,
  escaped Unicode, vector growth boundaries, wide source maps, 16MiB raw blobs,
  malformed JSON after partial allocation, and invalid refs/integrity.
- Use real Bazel parity and source quarantine on 1,000 and 5,000 source fixtures.
  Keep the 8MiB admission attempt at 5,000 sources even if it fails; then test a
  predeclared 64MiB record domain and 128KiB cache target. Record failure cleanup.
- Audit evidence and publish the implementation, complete report, RFC update,
  raw outcomes and action journal to the existing PoC branch.

SQLite C memory, allocator metadata/internal realloc overlap, existing objects,
other threads, runtime/producer/control/path memory and process-wide admission
remain separate open work. Passing sampled traffic bounds is not a proof over
arbitrary JSON or a total-memory M0 qualification. Stop this increment after
the above finite acceptance, retaining every failure and limitation.

References consulted before implementation:
- [Rust GlobalAlloc contract](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html)
- [Thread-local storage behavior](https://doc.rust-lang.org/std/thread/struct.LocalKey.html)
