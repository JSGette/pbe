# Source ingress batching and immutable edits

Parent e3 / commit86cccb0. Freeze before implementation or candidate timings.
Windows x86_64 NTFS and WSL x86_64 ext4 on SSD E:. Same optimized native build
profile: Rust O3/fat LTO/one codegen unit/native CPU, optimized C/C++ dependencies.
Reuse canonical CAS/arena/transaction/quota/reader/GC and e3 source validation.

Observed: 1024 x1KiB ingress is1.294s Windows /4.627s WSL. Source inspection
shows one put/cas_publish per blob/directory: quota admission, checkpoint,
pack-before-index durable publication, inventory. Do not infer the percentage
attributable to each OS syscall; collect first-scan/publish/second-scan timing
and actual batch/record/byte counters before claiming a mechanism.

Two distinct arms:

1. Full live ingress, two scans, batch limits1/16/64/256 records with a fixed
   256KiB encoded pending-record budget. Retain the single-record instrumented
   control, canonical IDs, fail-closed quota and final snapshot publication.
   This remains best-effort live capture: no watcher, metadata shortcut,
   atomicity or ABA guarantee. Keep e3's default snapshot format for regression;
   explicit v2 snapshot format contains only canonical tree identity, not an
   assertion that edits re-scan a live workspace.
2. Explicit immutable edits over v2 CAS trees. Bounded EditBatch of up to16
   operations, at most64KiB changed bytes, <=512 staged records /1MiB encoded
   bytes. Copy changed paths, preserve other IDs and old snapshots. Support
   put/delete/mode on files, mkdir and atomic file rename through an explicit
   remove/add sequence in one batch; reject unsafe paths, case collisions,
   overflow and invalid types. A named head uses snapshot+generation CAS under
   the existing writer lock, in the same commit as the new root/bindings.
   Generation rejects stale A→B→A editors. Reads/edits use only CAS, never a
   workspace or mtime hint. This is a finite directory codec, not million-wide
   pages, a watcher, general SourceFs, or full P01/P02 qualification.

Correctness before serial timing, independent Python tree/byte oracle:

- Identical snapshot/tree IDs and contents for all import batch controls;
  duplicates, nested/empty dirs, byte cap, oversized/invalid configurations.
- Import interrupted at batch/final publication, quota rejection, successful
  retry and no new snapshot binding on failed ingress; original e3 corpus and
  c3 regression on the candidate binary.
- A deterministic two-scan negative control constructs a matching mixed tree
  that never existed as a whole; preserve the accepted result as evidence of
  the live-capture limitation, never count it as an atomicity pass.
- Explicit edit operations, same-tree identity, no-op/revert, multi-edit atomic
  rejection, wrong head/base/generation, competing fresh processes, and ABA.
- Parent crash before/after head commit; reader-visible old/new roots, GC and
  retry; old snapshots remain readable after workspace removal.
- Integrate an edited plan/source snapshot with e3 actions/AC and fresh output
  consumer; one input edit reexecutes only the affected leaf and join.

Benchmark five serial blocks per host, hosts never simultaneous:

- Fresh-CAS import16/256/1024 x1KiB files, batch1/16/64/256 in rotated order;
  repeat unchanged import into the same store separately. Independently hash
  oracle outside timed spans. No OS page-cache eviction/device-cold claim.
- v2 initial import separate from explicit edit timing. At16/256/1024 files,
  20 sequential one-file edits per block, alternating bytes; five batches of16
  distinct-file edits per size. Record path-directory visits, staged records,
  encoded bytes, commit counts, native/process time and parent peak RSS.
- Tiny actions regression is correctness only; no new Bazel ratio or compiler
  scaling claim. Peak RSS includes runtime/backend; encoded-byte bounds are
  not owner-complete RAM accounting. n5 p95 is max; no tail-confidence claim.

Retain every failed candidate/control and source/build receipt. Audit archive
hashes, source parity, canonical IDs, batch budgets, raw counters and summary
statistics. Publish code, full report/replay, RFC and M0 ledger to the same
PoC branch. All commands/edits logged. Do not close G1/M0 or claim production
stability from this bounded experiment; Mac/ARM remain explicitly deferred.

Pre-timing refinement after s1: native JSON argv exceeded Windows206/LinuxE2BIG
in the80KiB rejection test; requests>16k characters now use a retained control
file, with a1MiB native read limit. Its read is included in native time, writing
the harness control file is outside the process timer. This is request transport,
not an artifact output tree. A directory-rename negative control published an
unreadable depth65 child on both hosts. s2 rejects directory renames explicitly;
file rename remains atomic, subtree deletion is allowed. No timings preceded
these correctness-driven refinements.

Paired follow-up frozen after s2 Windows timings, before s3 build/timings:
batch256 was slower than64;16-file edit took about150ms. Code shows reference
put recomputes Record::id in a linear scan for each pending child reference.
Candidate s3 prepares each ID/encoding once and indexes batch membership,
retaining immutable conflict/missing-child checks and the same store transaction.
One binary contains reference/indexed paths selected per request, and the same
relaxed Record::id counter on both paths. No compiler/storage policy change.
Five paired blocks, rotated mode order, inventory16/1024, fresh imports at
batch64/256, five1-file and five16-file edits per fixture. Native/process/parent
RSS and actual ID-call counts retained. This follow-up diagnoses and tunes the
observed regression; it does not replace/discard the s2 matrix. Repeat source,
fault, action and numeric regression corpora on the changed publication helper.
