# Namespace layout and latency attribution protocol

Parent76484ea; previous n5 evidence retained. Windows/WSL on E:-backed storage,
serial host campaigns, O3/fat LTO/native CPU, WAL/FULL,8MiB SQLite cache,
4GiB quota,128 records/1MiB pending unchanged. No production/G1 claim.

Observed Windows10M/k100 tail:941.832ms native,78.125ms CPU,2.219ms open;
normal107.556–209.581ms,62.5–78.125ms CPU. Exact algorithm counters,
allocations and OS read/write counts/bytes match. This supports off-CPU delay,
not an established SSD/scheduler/antivirus cause. First add phase telemetry:
put prepare/lookup/total; quota/admission/checkpoint; pack write/fsync;
index apply/commit; namespace work/publication; Store close. Timings overlap
where nested; never sum inclusive scopes. Preserve every sample/outlier.

n6 = n5 plus phase telemetry and generated ladder fixture; original CAS IDs.
n7 = n6 plus front-coded leaf paths and packed4-bit absolute branch prefixes,
128-entry leaf cap. n8 = n7 with2048-entry cap. Both new codecs retain32KiB
payload/64 direct refs limits; distinct snapshot/page domain names. No silent
read/migration of old snapshots. The grouped-collapse byte lower bound must
be re-derived for compressed paths (at least7 bytes/entry plus page header).

Hypothesis: compression reduces bytes; higher leaf cap allows compression to
reduce deep-chain page count. Counterexample probe: directory/file ladder,
shared4 versus unique blobs, depth1024 including file component.64-ref bound
may still force pathological chains. Do not select solely on all-directory
depth1024 or shared-blob wide seeds. No ref-indirection/tree rewrite in this
slice; a failure is a reportable representation decision.

Qualification before final timing: inherited namespace correctness, independent
canonical codec/root oracle, front-code prefix/case/path-length boundaries,
127/128/129 and2047/2048/2049 counts,64/65 unique refs, mixed edits,
deep/ladder delete/revert, range and old/new snapshots, corruption, stale heads,
quota rejection/retry,8/16 readers, crashes and action/local-AC integration.
Adapt only fixture sizes where compression would prevent reaching the declared
fault/admission boundary; preserve both old checks and the adaptation reason.

Tail attribution: n5 versus n6,30 fresh-clone10M/k100 edits each, rotating
order; same bytes/seed, compare exact roots/counters and profiler overhead.
No fsync disable, host tuning, or slow-sample deletion. Distinguish reproduced
phase attribution from the original uninstrumented spike, which cannot be
retroactively attributed to a syscall.

Layout benchmark: n6/n7/n8,5 rotating-order blocks; each on a fresh quiescent
copy of its own format-specific seed. Flat10k/1M/10M with k1/100; directory
depth1/16/128/1024; ladder depth1024 shared4/unique blobs.180 edit samples/host.
Copy/fsync and all independent audits outside timing; no concurrent build/copy
campaign/hash.30+30 tail samples produce240 total edit samples/host.
Every case validates old/new point values and head generation; canonical IDs
are checked within a format, semantic stream digests across formats. Fully
audit every seed and final-block final tree; report persisted bytes/records,
peak RSS/Rust allocation, page accesses/pack reads and phase timings.

Keep5-sample p95=max clearly distinguished from30-sample nearest-rank p95.
Original25ms single-small-edit gate unchanged. Stop after all candidates and
negative controls are tested, archives verified, full report/RFC/ledger and
source pushed to the existing PoC branch with publication readback. Full
SourceFs, all M0 gates, native Mac/ARM and long-lived soak remain separate.

Pre-measurement build receipt: initial Windows n6 failed (module before crate
inner attribute; missing storage-module Instant qualification). Retain failed
source/build logs. Fixed telemetry candidate is n6a; protocol references to
n6 mean this same-format candidate. No timings were collected for failed n6.

Qualification retained failures: the first4096-byte test used240-byte path
components, violating the inherited128-byte component policy; corrected to
31×127-byte components plus128-byte final name. No native change for this.
n7 passed namespace checks but action seal rejected its snapshot: forest's
format dispatch still named radix-v1. Final n7a/n8a fix this dispatch only;
n7/n8 source/build evidence is retained. Final candidates: n6a/n7a/n8a.

Further pre-measurement rejection: Windows n8a reused the n7a executable from
the shared Cargo target because copy2 preserved source mtimes. Qualification
rejected the snapshot domain immediately; identical binary hashes confirmed
the artifact error. build.py now refreshes copied source mtimes before Cargo.
Final candidates are n6a/n7a/n8b; n8b has exactly n8a source content, rebuilt.
No invalid n8a performance samples exist. All final candidates must pass the
format-specific independent oracle before measured runs.
