# Registered CAS source-tree experiment — 2026-12-05

Parent commit 32280b5bad09b03b67db835385f07f0edb09497c50aaafa4953a246226d47756.
Windows x86_64/NTFS and WSL2 Linux x86_64/ext4; Mac/ARM remain deferred.

Implement canonical directory nodes and a source-snapshot descriptor in the
existing CAS, with a WAL/FULL root-registration transaction. Use existing
generation locking; do not introduce a second artifact store or output tree.
Flat v1 action contexts remain readable. A v2 context binds a source snapshot;
its plan, tool and sources are resolved from that snapshot, not from a workspace.
The fixture action key remains based on its exact observable byte-input contract.

Finite portable-ascii-v1 profile: ASCII names, sorted exact-case lookup, reject
case-fold collisions and Windows-reserved/ambiguous names, symlinks/reparse points,
special files, unsafe paths and unsupported glob syntax. Preserve empty dirs and
Unix execute-bit boolean; Windows has no POSIX execute bit and records false.
No Unicode normalization or implicit case conversion. Limits: depth 64, 10,000
entries per complete scan, 4,096 entries per directory, <=1MiB directory metadata.
Reject unsupported cases explicitly. Generic cross-platform VFS/symlink support
is not claimed. Source reads from the snapshot have a separate finite size limit.

Snapshot creation ingests a complete candidate tree, then independently scans and
hashes the workspace again. Publish the descriptor/root only if both digests
match. Exclude the selected CAS subtree explicitly in the descriptor; reject a
workspace inside/equal to CAS. This detects tested intervening mutations, not
atomic point-in-time coherence against arbitrary concurrent/hostile writers.
Candidate/orphan CAS objects are retained. Automatic GC and incremental watcher
ingestion are not implemented. Repeated scans may share CAS bytes/directory nodes
but still read the workspace; measure these costs honestly.

Provide snapshot-relative stat, list, bounded file read and file glob (*, ?, **)
with root/directory witnesses, including missing-path observations. Queries never
fall back to live workspace paths. They verify traversed metadata and requested
file bytes; do not claim eager whole-tree closure verification for every lookup.

Before timing, qualify on each host:

- Native O3/fat-LTO/native-CPU builds and units, immutable sources/binary receipts.
- Independent Python reconstruction of directory/snapshot digests and complete
  CAS closure; canonical roots across identical creation orders and locations.
- Snapshot reads/list/glob/missing observations after quarantining the workspace;
  an old root stays unchanged after edit/add/delete/rename and empty-dir changes.
- Localized directory reuse on one-file edits, CAS exclusion, case-sensitive
  lookup and rejecting invalid names/patterns/collisions/symlinks where creatable.
- Linux execute-bit change; Windows explicitly records the unavailable POSIX
  attribute. Record capability limitations; do not label them passed.
- Corrupt/missing file and directory blobs, corrupt descriptor/root registration
  fail closed on affected reads; no workspace fallback.
- Mutation between passes rejects root publication. Kill before root registration
  and after registration; only the committed root remains queryable without source.
- Execute the existing five-node diamond using only snapshot plan/tool/source
  objects after workspace quarantine; compare actual Bazel output bytes. Warm AC
  runs zero actions. An unrelated snapshot edit changes ContextId but reuses AC;
  a source edit invalidates only the affected action closure.
- Rerun the existing 39 action correctness cases with the new binaries on both
  hosts, including child containment/AC/crash boundaries. Audit old evidence from
  pinned snapshots, not by requiring old experiments to match new source code.

Performance: five cold/unchanged/one-file-edit snapshot cycles per host over 1,000
small files in 20 directories, then five source-free snapshot-query requests per
host. Windows then WSL serially, no concurrent checks/builds. Record full fresh
process monotonic wall time, bytes scanned, CAS object reuse/new object counts,
root identities and independently reconstructed closure. No CPU/RSS/Bazel speed,
whole-engine ByteBudget, general compiler, phase-free scheduler or M0 promotion.

Publish all source, protocols, raw failures, audit, full report/replay and RFC v0.15
to the existing authorized PoC branch; final Git/API receipts remain external.

Pre-timing clarification: explicitly test a copied real v0.14 sealed context/CAS
with the new coordinator, not only freshly serialized v1 contexts. Windows
symlink creation may fail with WinError 1314; retain that capability limitation
and separately attempt an owned directory junction to exercise reparse rejection.
