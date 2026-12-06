# Bounded WAL checkpoint cadence

Parent e9ea4fd; follow-up to RFC v0.28. Freeze before native changes/timings.
Apply investigate-first and lean-build: reuse n6a's compatible n5 namespace,
CAS/AC, SQLite quota arena and phase telemetry; no tree-format redesign here.
All actions logged. Windows E: NTFS and E:-backed WSL ext4, serial measured
host campaigns; O3/fat LTO/one codegen unit/native CPU. Native Mac/ARM deferred.

Observed mechanism: every cas_publish executes wal_checkpoint(TRUNCATE), then
pack write/sync and a FULL SQLite commit. 10M/k100 produces four publications.
Worst previous instrumented samples: Windows247.950ms with checkpoint100.680ms
and commit82.716ms; WSL250.634ms with checkpoint89.840ms and commit106.323ms.
These are nested measured intervals, not a physical-device attribution.

Candidates (all same CAS IDs and semantic operations):
- cp0: n6a plus common policy/peak instrumentation; checkpoint every publish.
- cp1: skip checkpoint when the conservative next-transaction WAL budget fits.
- cp2: cp1 plus an eager checkpoint when WAL length reaches8MiB.
No fsync disable, NORMAL synchronous, auto-checkpoint, cache-size, batch-size,
quota, pending-bound or GC/relocation changes. Maintenance paths keep their
existing checkpoints. Failed candidates retained with separate names.

Bound assumptions: pinned modern bundled SQLite, default local Unix/Win32 VFS,
4096-byte pages, cache_spill=OFF, wal_autocheckpoint=0, synchronous=FULL,
one coordinated writer, fixed native SQL with no savepoints/DDL/VACUUM in the
publish transaction. Exclude arbitrary external SQL writers and custom VFS.
Inspect actual main/WAL sector size (<=64KiB) and SQLite version at runtime.

For quota Q: M=Q/4 metadata envelope; D=M/4 main-DB cap; W=M/2 WAL cap.
Conservative next transaction T=32+(D/4096)*4120+1MiB, reserving every allowed
DB page plus frame headers and generous alignment margin. Require current
WAL length+T<=W; otherwise successful TRUNCATE before pack append. Busy returns
backpressure, never waits with the writer lock. cp2 also checkpoints at8MiB;
the hard fit guard always applies. Reserve/check SHM growth under M/8 and
other allowed metadata under M/8, so D+W+M/8+M/8<=M. Check actual metadata at
every existing inventory point and instrument high-water lengths. Pack
admission and committed-end recovery unchanged. This is a logical owned-file
envelope, not a whole-volume/VHDX/NAND quota or universal SQLite proof.

References checked before implementation (paraphrases, not source copies):
- https://www.sqlite.org/wal.html : modern SQLite writes changed pages once
  per transaction; FULL commits sync WAL; readers may prevent full checkpoint.
- https://www.sqlite.org/pragma.html#pragma_cache_spill : disabling spill
  prevents dirty-page writes during the transaction; max_page_count alone
  does not cap a growing WAL.
- https://www.sqlite.org/walformat.html : WAL-index uses32KiB regions, first
 4062 and subsequent4096 frame references; provision a conservative ceiling.
- https://www.sqlite.org/c3ref/c_fcntl_begin_atomic_write.html : main and journal
  file pointers expose the VFS file methods used to inspect sector sizes.

Correctness before timing, per host/variant:
1. Inherited42 namespace cases: canonical/revert/mixed edits, path/type/case,
   generation ABA, scale/seek, quota, faults,8/16 readers, GC/relocation,
   corruption and action/local-AC integration, unchanged oracle.
2. Q32/64/256MiB and4GiB budget/runtime facts and envelope equations.
3. Q32MiB pinned SQL snapshot: writes until policy requires checkpoint,
   exact old-reader state, rejection before pack append, release/retry.
4. Q256MiB idle connection retaining WAL across processes: repeated edits,
   observe at least two policy-triggered checkpoints, bounded file peaks,
   canonical roots and head generations; distinguish idle from pinned reader.
5. Active-WAL crash/restart before/after pack and index commit, plus policy
   skip/actual-checkpoint hooks. Verify old/new head, tail trimming and SQLite
   integrity, including recovery with a retained connection.
6. Independent math/observed file-envelope audit and binary/source identities.

Performance per host: common fresh-clone seeds, same format/bytes and edits.
Five rotating blocks of cp0/cp1/cp2: flat10k/1M/10M at k1/100/10000, directory
depth1024 k1, unique-file ladder1024 k1 =165 samples. Thirty rotating triple
10M/k100 tail blocks =90. Five alternating n6a/cp0 pairs10M/k100 quantify added
instrumentation =10. Total265 samples/host,530 combined. All slow samples stay.
Copy/fsync, validation and independent audits outside native edit timer; no
concurrent build/benchmark/heavy I/O. Report native/process/CPU/RSS/Rust,
checkpoint/commit/close phases and counts, WAL/metadata peaks and final lengths.

Reuse immutable n6a seeds from the previous study, verify hashes and every
entry once (10k/1M/10M/depth/ladder). Every sample checks old/new point values,
head generation and exact roots/counters across candidates. After timing,
fully audit final-block10M/k10000 and both deep scenarios for all three variants
(9 trees/host); other edit groups retain point, canonical-ID and prior seed
proof. Cross-host roots must agree. p95 n5=max; n30 nearest rank.

Stop this slice after all candidates, negative controls and crash cases are
tested, archives independently verified and full report/RFC/ledger/source
pushed/read back in the PoC branch. Preserve25ms gate. No G1/G2/M0 pass,
production SourceFs, arbitrary long-lived scheduler or power-loss claim.
