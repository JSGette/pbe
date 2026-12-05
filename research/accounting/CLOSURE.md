# Decoded-record ledger

Continuation of the [native closure ledger](../slice/CLOSURE.md). Scope/schema/identity/lifetime remain there; this table adds actual owned decoded capacity for the pinned Rust representation.

| Kind | Unique records | Encoded data bytes | Encoded refs bytes | Decoded owned bytes | Largest decoded record |
|---|---:|---:|---:|---:|---:|
| artifact | 1000 | 249000 | 68000 | 311000 | 311 |
| blob | 1000 | 256000 | 2000 | 400000 | 400 |
| configuration | 1 | 202 | 2 | 189 | 189 |
| configured-filegroup | 11 | 3744 | 2959 | 4459 | 409 |
| context | 1 | 88200 | 67135 | 131440 | 131440 |
| definition | 11 | 26906 | 748 | 56445 | 5545 |
| dependencies | 11 | 67681 | 67681 | 97328 | 9616 |
| depset | 33 | 269815 | 268033 | 373183 | 88735 |
| module | 1 | 22452 | 2 | 22596 | 22596 |
| provider | 11 | 3509 | 2222 | 4158 | 378 |
| target | 1 | 201 | 135 | 298 | 298 |

Total owned decoded bytes across all unique records: 1401096. This is a census sum, not simultaneous live memory or RSS.

Charge is sizeof(Data) in its separately owned Box plus owned String/Vec capacities, recursively; array element inline storage is included once. The enum has a fixed inline cost even for a short blob. Source maps decode to Vec pairs, avoiding opaque BTreeMap node accounting. WSL differs in OS-name string length; per-host census is in [summary](results/summary.json).

Workspace admission uses the documented conservative encoded-length formula. Its reserved peak is not measured allocated scratch. The 64 cache slots are charged separately; Arc/lease bookkeeping, SQLite, allocator overhead, stacks, paths/control/diagnostics and the exact-acquisition gateway are outside the domain. No total-memory qualification follows.

Lifetime: decoded Box and owned buffers drop before the child lease; the already closed staging parent returns root credit only after that child is released. Cache eviction drops only entries with no external Arc owners. Measured consumer use may load a record repeatedly; its family totals are load totals, while this table uses the separate unique-record census.

Evidence: [Windows perf correctness](results/windows-perf-check-v1/check.json), [WSL perf correctness](results/wsl-perf-check-v1/check.json), [Windows perf pairs/census](results/windows-perf-bench-v1/benchmark.json), [WSL perf pairs/census](results/wsl-perf-bench-v1/benchmark.json).
