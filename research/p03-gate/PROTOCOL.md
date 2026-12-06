# Mandatory P03 full-read gate follow-up

Parent f418468; immutable v9 P03 adapter reference. n12a namespace work is frozen.
Original RFC v0.4 P03 calls for >=100k full point reads/s and >=20k mixed node
commits/s at 256MiB on reference NVMe. Existing Windows SQLite result (~76.5k/s)
misses the first goal; WSL SQLite passes. Rocks tuning did not justify adoption.

Do not substitute index-only reads, old namespace timings or record transactions
for these metrics. All candidate work preserves O3/fat LTO/native CPU, FULL/sync,
checksums, exact-byte verification, pack-before-index and reader/GC lifetime.
Large fixtures/builds stay on SSD E: and E:-backed WSL ext4. Hosts run serially.

Diagnosis: v9 versus pg0 (identical implementation plus four timing counters),
SQLite and default RocksDB, full/index-only read, three blocks of 100k queries
at actual 100M inventory, one warmup before each measured arm. Preserve all
observations; counters are diagnostic and never used for acceptance timing.
Break down index lookup, pack length metadata, pack read and checksum. Both
variants must return identical verified counts and independent payload sums.

Candidate protocol will be frozen after diagnosis, before candidate timings.
The 8-byte-key / 48-byte-locator P03 adapter is an explicit existing scope;
passing it does not qualify the newer shared 256-bit CAS schema or all of G2.
The closure ledger must identify the remaining bridge, not copy its success.
