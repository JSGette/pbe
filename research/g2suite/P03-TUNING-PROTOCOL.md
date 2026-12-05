# P03 tuned control and concurrent submitters

Candidate v6; unchanged canonical payload/pack codec and synchronous atomic
boundaries. Prerequisite: 20 lifetime/submitter cases per host plus original
publication recovery corpus rerun on candidate with Bloom enabled.

Copy the closed 100M RocksDB fixture; retain original baseline. Rebuild copied
SSTs with 10-bit Bloom filters, partitioned filters/two-level index, all filter
and index blocks charged to shared cache, no pinned L0 metadata. Force
bottommost compaction; record copy cost separately, full rewrite wall/CPU/I/O
and changed SST names. Read reference SQLite and tuned RocksDB in alternating
order over three blocks, uniform/sequential/Zipf 0.8/1.2, 20k full values.
Run the same trace once as a declared warmup before each measured row; retain
warmup costs and receipts. This controls guest file-page reuse, not device cache.

1/4/16/64 real submitter threads feed one declared database actor with bounded
queue capacity equal to submitters. Three repetitions of 1000 operations at
95/5 or 50/50 read/write, budgets 32/96/256 MiB, fresh 10k-record fixture for
each arm. Every write is its own durable publication, intentionally distinct
from primary 1024-node batched throughput. Expected versions are tracked by
the actor independently of stored bytes. Include queue time in client p95.

Three fresh mixed-size lifecycle repetitions per backend, same 100k shape,
1024-node batches, updates/read/cursor/delete/relocate/reclaim/compact as v2.
Compare full lifecycle and component cost, no choice based only on point get.
OS RSS and all available native/Rust counters retained; profile violations
remain failures. OS process file/storage I/O does not prove SSD device-level
amplification or separate filesystem journal overhead.

This adapter is a graph-shaped KV/pack economics probe with 8-byte logical
catalog keys and 48-byte locators. It is not the final CAS schema with
256-bit record-ID keys plus logical binding indirection. Its throughput must
not be promoted as production CAS/AC throughput or used to close untested
key-shape/integration cells. Original immutable Store P04 remains separate.
