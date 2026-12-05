# P03 component write accounting, Linux diagnostic only

Candidate v6 with Bloom enabled, both backends, same mixed 100k shape and
1024-record FULL/synchronous transactions. Separate fresh trace fixtures.
Run ingest, full update, half deletion, relocation, GC and compaction.
strace -ff -yy captures write/pwrite/writev/pwritev return bytes per descriptor;
retain compressed traces. Separate pack, SQLite DB/WAL, RocksDB SST/WAL,
manifest and other metadata. Denominator: the two successful canonical
ingestions (key plus payload, as reported by the native fixture).

This diagnostic is excluded from throughput comparisons. Syscall writes
are neither block-device writes nor filesystem-journal / SSD NAND writes.
Observer overhead and Windows parity remain unqualified. Unexpected trace
forms must fail accounting rather than silently disappear.
