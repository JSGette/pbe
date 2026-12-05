# Allocator-observed decoder ledger

Extends the [owned decoded ledger](../accounting/CLOSURE.md). Domain: successful
Rust allocation requests inside each admitted synchronous load, through Box<Data>.
All successful realloc new sizes count in full; freed requests remain in the sum.
This is allocation traffic, not a simultaneous live peak or total process heap.

The table is the unique-record census of the 5,000-source graph on Windows.
WSL has the same cardinalities and context/blob/module observations; configuration
string lengths differ. Per-host values are retained in [summary](results/summary.json).

| Family | Records | Total requested bytes across loads | Largest load traffic | Largest traffic/reservation |
|---|---:|---:|---:|---:|
| artifact | 5000 | 3,460,000 | 692 | 3.4082% |
| blob | 5000 | 2,330,000 | 466 | 10.6881% |
| configuration | 1 | 457 | 457 | 2.6832% |
| configured-filegroup | 51 | 55,066 | 1,086 | 4.0027% |
| context | 1 | 1,971,927 | 1,971,927 | 6.6805% |
| definition | 51 | 617,230 | 12,231 | 9.4321% |
| dependencies | 51 | 1,315,986 | 26,058 | 5.6677% |
| depset | 153 | 5,401,503 | 1,383,399 | 6.0883% |
| module | 1 | 112,422 | 112,422 | 96.6522% |
| provider | 51 | 49,113 | 963 | 3.8033% |
| target | 1 | 698 | 698 | 3.9886% |

Totals across loads are not simultaneous residency. The per-load gate is
`traffic <= reserved`; retained capacity still has its own existing charge check.
Failed decode/integrity attempts retain traffic metrics and cleanup receipts.
The 16MiB synthetic raw blob is outside this census and leaves 3,894 bytes of
reservation slack. Synthetic refs test integrity parsing, not closure completeness.

Uncovered: allocator metadata and internal temporary memory, SQLite C allocations,
pre-existing buffers, work on other threads, cache/lease control, paths/diagnostics,
stacks, exact gateway and producer/runtime. TLS does not propagate to spawned work.
The allocator wrapper adds no pointer headers, and forwards layouts unchanged.
It is a diagnostic feature; ordinary O3 binaries do not install it.

Evidence: [Windows](results/windows-study-v2/result.json),
[WSL](results/wsl-study-v2/result.json), [protocol](PROTOCOL.md), [report](REPORT.md).
