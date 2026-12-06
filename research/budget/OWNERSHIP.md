# Reservation scope and ownership review

This is the b4 **finite SQLite composition**. Legacy standalone adapter/eval,
RocksDB, namespace and action-process commands are not covered by this budget.
Their earlier evidence remains separate. The atomic opcode rejects invocation
through the legacy entry point without initialized admission.

| Owner | Admission | Lifetime / actual resources |
|---|---|---|
| Runtime | 4 MiB Rust window, once | bounded JSON requests/results, bookkeeping, error strings; process lifetime |
| Platform | 8 MiB non-heap headroom, once | observed allocator/runtime/main-stack overhead; process lifetime |
| SQLite | B/4 before opening Store | connections, statements, pages, native buffers; released after Store/connection destruction; `sqlite3_hard_heap_limit64` enforces native requested bytes |
| Store | 4 MiB Rust window before opening Store | bounded records, locator reads, publish/relocation scratch, metadata cursors, reader/GC guards and trace; released after Store destruction |
| Evaluator | 4 MiB Rust window before constructing Eval | bounded frame/event/query windows and result roots; pool and DB construction occur inside this window; returned roots remain under Store/runtime windows |
| Workers | each: 1 MiB stack allowance + payload length + 64 KiB heap | 512 KiB requested stack; bounded 2W job/completion channels; one payload per worker; lease owned by Pool, dropped after joining threads and destroying channels |
| Atomic buffer | length bytes before fallible allocation; length <= B/8 | `OwnedBytes` drops Vec before its Lease; Arc aliases retain the charge until last owner drops |

The System allocator stays unchanged. Its global requested-allocation counter
is independent of the ledger; SQLite uses its own native counter and hard limit.
OS peak RSS includes additional resident pages and is checked separately.
OS filesystem cache is not process-private heap and is not included in the RAM
cap. Disk quota remains a separate input. This is not a cgroup/Job Object cap or
a mathematical guarantee for every platform allocator/stack implementation.

Coarse windows reserve before operation allocations. The Rust-window assertion
at teardown detects a bound violation; it cannot retroactively prevent one.
Consequently this experiment qualifies explicitly bounded work units with the
listed implementation bounds and measured counterexamples. It does **not**
establish a universal hard Rust-heap limit or complete per-object ownership for
arbitrary future code. A new component or larger bound requires admission and
qualification before reuse of this result.

Bounds reviewed: control JSON <=32 KiB; session <=64 commands; ACK/reader control
line <=128 bytes; policy <=4096 bytes; source <=64 KiB; canonical record <=1 MiB
and <=64 references; metadata values <=64 bytes before Rust copy, range keys
<=320 bytes and GC IDs <=32; pack directory <=256 files checked while scanning;
relocation trace retains last32 snapshots and reports how many were omitted;
range windows <=128 in composition; subscribers <=64; quantum <=1024;
workers in1/4/8/16. Diagnostic stress streams receipts instead of retaining10k
results in RAM. The proof-only native-heap exhaustion probe deliberately asks
SQLite for more than its hard limit and verifies transactional rollback.

One composed request runs at a time in each process; writer/reader pin semantics
are inherited from c3. Independent reader processes each have their own budget.
Multiple processes are not claimed to share a global machine-wide cap. Real
thread contention is tested separately on the reservation ledger.

Failure paths reviewed: failed reservation does not modify admitted bytes;
failed Vec reservation drops its lease; partial worker spawn unwinds Pool and
joins already started workers; cancel stops workers before joining; SQLite
errors close/rollback connections before native/ledger assertions; process
death releases OS locks and memory. Partial spawn failure is code-reviewed,
not artificially forced in this campaign. Existing crash tests validate reopen
and publication invariants, not RAII inside an already terminated process.

Remaining scale bridge: bulk evaluator seeding/deletion and logical GC still
use bounded-by-disk transactions, not streamable1M admission proofs. New
CAS256 tables must get their own1M→100M sparse-demand proof, including full
reads and closure operations. Standalone v9 scale/fairness evidence is retained
by hash but does not prove these changed paths. Full G2/G0 stays open.
