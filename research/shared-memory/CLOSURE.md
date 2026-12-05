# Fixed record/SQLite admission ledger

This increment adds a common authority for two disjoint domains in one fresh
consumer/census process. It is not a process RSS limit or a cross-process worker
budget. See [protocol](PROTOCOL.md), [cache amendment](CACHE-AMENDMENT.md),
[results](REPORT.md) and [prior record-domain closure](../projection/CLOSURE.md).

Before SQLite opens a database, reserve record capacity R and SQLite capacity S
from an existing ByteBudget root T; reject overflow or R+S>T. The record lease
lends its whole capacity using the existing sub-budget ownership semantics.
Closing that parent cannot return credit while child record owners remain live.
SQLite receives a fixed reservation held until the connection is closed. Unused
capacity cannot be borrowed dynamically between domains. Root peak therefore
records reserved capacity, not actual allocation traffic or simultaneous RSS.

The standalone CLI configures SQLite MEMSTATUS and a heap-backed default page
cache before initialization, installs/queries the built-in hard heap limit and
checks counters on cleanup. The implementation uses bundled SQLite with no
custom allocator or alternative page-cache implementation. A connection cache
target of S/4 (whole KiB, minimum 16KiB, SQLite i32 setting bound) is set/read back
before graph work. It is advisory; the SQLite heap hard limit is the separate
enforcement mechanism. Database open and cache configuration also run under it.
SQLite partitions below 64KiB are rejected before initialization.

For each checked normal/error path, record owners and Store close before prior
SQLite limits are restored and root leases released. The raw counters require
SQLite current=0, record used=0 and root used=0. SQLite highwater must not exceed
S; record reservation highwater must not exceed R. Thus the sum of those two
highwaters is a conservative upper bound <= T, not a simultaneous observation.
Kill tests qualify persistent lease/GC recovery; they cannot emit normal process
cleanup counters from the killed process.

The first implementation enforced S but retained an 8MiB page-cache target.
Both 5k runs exhausted a 4MiB partition. This expected resource failure is kept
as a failed experiment, with zero current counters after close. The amendment
changes cache policy, not graph semantics or the original hard-budget matrix.

Root-budget metadata, Arc/lease/control/path/diagnostic objects, pre-admission
lookup buffers, producer/runtime/stacks, system allocator overhead and OS caches
remain outside these two domains. Rust record reservations retain the pinned
finite decoder model and diagnostic allocation-traffic limitations. The bound
does not cover a future SQLite custom cache, disabled memory status, an embedded
application with unrelated SQLite clients, or an arbitrary multithreaded runtime.

Source/repository closure, executable-action graph, scheduler, larger-than-resident
native scale and aggregate worker admission remain open. No M0/G0–G6 promotion;
Mac/ARM remain deferred. Official [SQLite hard-limit conditions](https://www.sqlite.org/c3ref/hard_heap_limit64.html)
are part of the implementation assumptions, not a claim about all SQLite builds.
