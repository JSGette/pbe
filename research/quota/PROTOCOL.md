# Bounded pack retention / admission protocol

Frozen before implementation and measurements. Follow-up to RFC v0.21.

Reuse the v9 SQLite/pack Store, checksums, fsync-before-index publication,
OS reader lifetime lock, byte-window relocation and ACK/OS observer. Add only
a disposable SQLite quota adapter and resumable relocation. Preserve v9/rp3.

The quota is an owned regular-file logical-length budget, not a whole-volume
physical allocation, filesystem journal, VHD or NAND quota. Fixed 8MiB metadata
envelope: SQLite max_page_count=512 at 4096-byte pages; cache_spill=OFF;
checkpoint(TRUNCATE) succeeds before each transaction; no retained SQL snapshot.
Account DB/WAL/SHM/config/locks explicitly at checkpoints, including recovery.
Observe actual file lengths independently. Arbitrary external SQL writers,
VACUUM, network paths, aliases and uncoordinated legacy processes are excluded.

For total Q, metadata M=8MiB, normal pack admission P=(Q-M)/2, maintenance
pack ceiling 2P. Count every existing pack, including obsolete and orphan bytes.
A single kernel writer lock makes check/reserve/write one operation across
processes. Retryable backpressure must occur before payload allocation/write;
no waiting while retaining the writer lock. Reads retain only the GC lock.

Commit active generation + relocation marker atomically. Relocation skips
already-moved locators and runs bounded batches. Each publication commits a
monotonic active-pack end watermark with its locators. Recovery truncates only
uncommitted tail beyond that watermark (never committed reader bytes). An
interrupted relocation resumes instead of allocating another full generation.
GC may delete obsolete packs only after the last reader releases or dies.

Acceptance per Windows/WSL on SSD E:, optimized native build:

- Q=16/32/64MiB: fill normal allowance, hold two readers, delete half the index
  records, relocate, force backpressure, release/kill readers, GC, resume writes.
  Verify captured old locations until last reader closes, checksums and bytes.
- Legacy active-pack-only quota negative control with repeated relocation.
- Faults after reserve, pack write/sync, before/after index commit, mid-relocation
  and restart; verify no partial publication, no lost reservation, bounded growth.
- Concurrent producers cannot oversubscribe. Cancel a reserved but uncommitted
  publication and kill its owner; next producer can acquire admission.
- Metadata pressure fails closed; no observed owned-file length exceeds Q.
- Five serial timing blocks per host: write, relocate, GC, rejection and reader
  acquisition; native/OS wall, CPU, peak RSS and file lengths retained. Do not
  benchmark simultaneously across hosts or during compilation/copying.

Freeze every script/source snapshot with each run. Keep failed attempts. Audit
raw receipts independently, document scope and counterexamples, update RFC and
publish report/replay/evidence on the existing PoC branch. Stop this slice when
the above corpus passes; do not call it full G2, scheduler or production proof.
