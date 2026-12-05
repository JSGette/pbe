# Projected-record memory closure ledger

This is finite evidence for the pinned Rust/serde/SQLite implementation, not a
proof of a process-wide memory bound. See [measurements](REPORT.md) and the
[predeclared protocol](PROTOCOL.md). Earlier [allocation scope](../allocations/CLOSURE.md)
and [owned-capacity accounting](../accounting/CLOSURE.md) remain applicable.

## Reservation derivation

Let D be encoded record data bytes, R encoded canonical-reference bytes and N
the number of valid depset IDs. Before payload reads, reserve:

| Record/view | Reservation | Retained representation |
|---|---|---|
| projected context | 6D + 2R + 4096 | Box<Data>, three bounded Strings, source count |
| projected depset | 8D + 2R + 4096 | ordered typed IDs, explicitly grown Vec |
| full structured record | 64D + 4R + 4096 | earlier owned typed representation |
| raw module/blob | D + 4R + 4096 | raw bytes, earlier model |

The context parser uses serde_json's slice reader. Unescaped strings borrow the
input; escaped strings use the deserializer's reusable scratch Vec. Charging
the successful new-size allocation traffic of geometric scratch growth below
4D, plus the D input, bounded header strings/Box/fixed work and R input, motivates
6D + 2R + 4096. The sources map validates every key/value as a string but stores
only a count. Unknown fields still pass serde parsing; required/duplicate header
fields are rejected. This relies on the pinned decoder/Vec growth behavior and
supported record size/depth; an implementation change must requalify the model.

Pinned source review: serde_json 1.0.154 `SliceRead::parse_str_bytes` borrows the
unescaped fast path and extends the shared scratch only when decoding escapes;
`deserialize_str` clears length and reuses capacity. Registry source SHA-256:
`src/read.rs` = `523eec008a92c1be499978ee96bce7a8dc7d6ddff9a63b5ed404c19d01fb953a`,
`src/de.rs` = `cb55666913c47d86130e7bd48a9c35081ea9a4bb0e2c45ab6429912d905629c5`.
The inspected excerpts and Cargo lock version are retained in the action journal.

Each accepted depset ID contains exactly 64 lowercase-hex bytes, validated before
String ownership. Therefore D >= 64N even without counting JSON punctuation.
Requested String bytes total 64N. Explicit doubling of the Vec<String> gives
cumulative new-size requests below 96N plus a fixed small-N allowance on this
64-bit layout. Combined item/growth traffic is below 160N <= 2.5D. Add input D,
scratch below 4D, R and fixed storage: 8D + 2R + 4096 leaves finite headroom.
`try_reserve_exact` capacity is checked against the requested capacity, so an
unexpected Vec growth policy fails closed. Invalid huge IDs allocate no retained
String, though escaped input may already occupy scratch. Canonical refs are
validated/hash-fed directly from fixed-width encoded bytes, without JSON scratch.

The allocator probe includes successful Rust allocations/reallocations inside
the admitted load and compares their cumulative requested bytes with reservation.
It does not include allocator metadata, pre-existing allocations, other threads,
SQLite C allocation or allocations outside that scope. The 78 adversarial cases
and six real graph runs pass this gate. Requested traffic is neither exact live
heap nor an OS memory peak. Admission rejects an oversized request before the
payload; byte credits are returned after the last decoded owner drops.

## Separate SQLite observation

`sqlite3_memory_used` / `sqlite3_memory_highwater` expose process-global SQLite
allocation counters. `sqlite3_db_status` exposes connection cache/schema/statement
estimates; these are not disjoint additive categories. Reports store before-close
and after-close values on success and failures. All checked process closures
return SQLite current bytes to zero; SQLite highwater can exceed the 8MiB Rust
domain and does not fall when allocations are released. For 10k projected graphs
SQLite peak is about 9.82MiB. No common Rust/SQLite admission is implemented.

## Preserved and open contracts

The full raw payload and canonical refs are authenticated before projection;
corruption of discarded source bytes is rejected. Exact lookup, root leases,
producer/store schema, ordered providers, file hashes, no-source consumer gate,
concurrent publication/GC and crash recovery retain their existing contract.
Projection is opt-in and full/projected entries never share a cache instance.

Producer/runtime/control/path/diagnostic/Arc/lease storage, allocator internals,
stacks, general action graph/scheduler, cross-thread allocation observation and
larger-than-resident native graphs remain open. The [Bazel comparison](../bazel-comparison/REPORT.md)
adds OS memory observation, not common admission. M0/G0–G6 remain incomplete;
Mac/ARM remain deferred. No promotion follows solely from a lower reservation.
