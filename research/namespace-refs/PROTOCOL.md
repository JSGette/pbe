# Namespace reference pages: frozen protocol

Parent 190da0b. One new representation, n9a, compared with immutable n6a
(original compatible baseline) and n8b (front-coded 2048-entry leaves with
64 direct blob refs). Keep the original checkpoint-before-publish cadence;
the prior checkpoint experiment did not justify a common deferred default.
Windows x86_64 and WSL Linux x86_64, serial hosts, SSD E: and E:-backed ext4.
Native Mac/ARM remains owner-deferred. Every action is journalled.

Mechanism: unique-content ladder1024 has2046 entries that fit a compressed
leaf by bytes, but1023 distinct blob IDs exceed64 direct refs. n8b therefore
forms a deep radix chain; its loose collapse bound gathers/rebuilds it.
n9a moves the sorted blob reference vector into deterministic chunks of64
refs. Leaves with<=64 distinct blobs retain the direct codec. Larger leaves
use tag2, entry count:u16, blob count:u16, front-coded paths, kind/exec bytes
and a u16 blob slot (65535 for no blob); their direct refs are chunk IDs.
Chunks use a distinct kind, empty payload,64 refs except the last nonempty
chunk. Global blob order is strictly ascending. Max2048 entries=>32 chunks.
Every CAS record still has<=64 direct refs, every namespace payload<=32KiB.
Leaf/page/snapshot domains are new; no silent old-format read or migration.
Auxiliary refs must participate in publication, recovery, GC and relocation.

Scope: change only the namespace leaf representation and its decode/staging
seams, plus independent oracle/qualification. Keep radix grouping/order,
canonical edit/rebuild roots, absolute packed branch prefixes, iterative
traversal, 4096-byte/1024-component paths, atomic heads, local AC, CAS-only
artifacts, WAL/FULL,8MiB SQLite cache,4GiB performance quota and128-record/
1MiB pending bound. O3/fat LTO/one codegen unit/panic abort/native CPU; native
C optimization flags unchanged. No output-base, scheduler or broad refactor.
Reference-page reads and staging must be visible in counters. Decoded paths
can expand far beyond encoded page size; report RSS and Rust allocations.

Before timing, qualify all three variants with the existing adapted namespace
suite and independent Python model: canonical edit/rebuild/revert, aliases,
count/byte/depth bounds, cursor/range/scan, retained snapshots, head fencing,
action source resolution, GC, relocation, quota and process-crash recovery.
Extend unique-ref boundaries, new valid-hash malformed reference pages,
direct/indirect transitions and action/GC reachability of indirect blobs.
Keep failed build/test attempts; no timing until final qualification passes.

Frozen performance matrix per host, five rotating-order blocks:
- Shared/unique-content ladders at depths64,512,1024; one deepest edit and
  one deepest lookup each, on independent fresh fsynced clones.
- Directory chain depth1024; one deepest edit and lookup.
- Flat shared-content10k/1M/10M; edits k1/100/10000 and one point lookup.
- Flat unique-content10k; one edit and lookup (negative read-amplification control).
Thus255 edit samples plus165 lookup samples per host. Additionally thirty
rotating triples of deepest unique-content ladder1024 edits:90 tail samples.
Total510 per host,1020 combined. Native timers include Store close; OS wall,
CPU, RSS, Rust allocations, pack reads, encoded bytes, staging/flush counts,
file growth and phase scopes are retained. Never add nested trace intervals.

All seed hashes are recorded; independently audit all33 seed trees per host.
Existing n6a/n8b seeds may be reused only after hash checks. Every edit checks
old/new values and atomic head; every lookup checks the expected full entry.
Native semantic scan digests must match across formats. Full independent
audits cover every final-block edit fixture at its largest k:33 more trees
per host. Require roots stable within each format and equal across hosts;
different format domains intentionally produce different IDs. Check six
reader/writer format mismatches explicitly. All observations/outliers stay.

The25ms deep-edit criterion is unchanged. Five-sample p95=max; tail p95 uses
nearest rank over30. Fresh processes/clones are not physical-device-cold.
Disk metrics are logical lengths, not device writes or VHDX allocation.
Stop this slice after the complete frozen corpus, independent archive audit,
full report/decision, RFC v0.30/ledger update, authorized non-force PoC push
and GitHub hash readback. Do not equate this slice with full G1/G2/M0 pass.
