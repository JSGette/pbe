# pg1 — exact-read bounds, frozen before candidate execution

Windows diagnosis completed all 48 arms. Uninstrumented v9 full-read median
is ~88k/s; index-only is ~143k/s. The profile attributes ~1.85us per record to
pack metadata, ~2.4us to pack read and ~0.06us to checksum. This is a credible
mandatory-gate bottleneck. WSL diagnostic follows serially; no candidate
performance result is used to choose this protocol.

pg1 changes only storage.rs read_location. Check offset+length overflow first.
For nonempty records the exact positional-read loop proves the requested range
exists; EOF rejects the record. Verify SHA256 before returning any bytes.
For empty records retain the metadata bounds check: a zero-iteration read
cannot prove that its offset exists. Do not cache pack size: another publisher
can append after Store open. Locator size, 1MiB cap, generation lookup, locks,
FULL persistence, publish ordering, allocator and all write paths are unchanged.
An EOF error continues to contain `pack bounds`; detailed error text/order is
not a compatibility contract. No bytes are returned on any read/digest error.

Qualification before timings, on each host:

- 24 independent locator/pack cases x two backends x v9/pg1 proof wrappers.
  The wrappers use byte-identical storage.rs to the uninstrumented builds.
- Existing correctness.py and p03_lifetime.py on pg1: pack-byte oracle,
  atomic/crash recovery, corruption, missing pack, relocation, shared pin
  release/death, concurrent bounded submitters. Historical v9 evidence is
  reused for unchanged operations; new measurements are labeled pg1 only.

Uninstrumented performance, Windows then WSL, all O3/fat LTO/native CPU:

- Three blocks; v9/pg1 order alternates; SQLite/default RocksDB order alternates.
- Full reads on the verified actual100M diagnostic copies: uniform100k,
  sequential20k, Zipf0.8/1.2 each20k. One warmup before every measured arm.
  All48 measured +48 warmup observations retained per host. Native payload
  oracle verifies every read; Python independently checks uniform/sequential
  sums, with paired sums required for every distribution.
- Same three-block lifecycle as prior P03: ingest100k mixed32/128/1k/64k bytes
  in1024-node atomic batches, complete reads, update version, cursor, delete
  half, relocate, GC, compact and complete survivor read. Twelve traces/host,
  ten operations each, including process open/close in lifecycle totals.

Decision: selected SQLite must reach median >=100k full uniform reads/s and
>=20k mixed node commits/s; every observed process peak RSS <=256MiB.
Report all samples and minima, not only medians. The warmed OS-cache read
profile is explicit; cold warmup costs are retained, never advertised as
passing the warm threshold. Lifecycle SQLite median must not be >1.20x the
matched default RocksDB control. Correctness must pass in full. An improvement
that still misses a mandatory threshold remains a failure of that threshold.

This closes only the measured adapter obligation if successful. Logical-key
schema remains8-byte keys/48-byte locators. Shared256-bit CAS/AC scale,
owner-complete ByteBudget and full G2/G0 are separate. Write amplification
and platform claims cannot be promoted by this read-only implementation edit.
No additional namespace tuning or production feature is in this experiment.
