# Canonical paged namespace / P01 scale

Parent s3, commit6e3777c. Freeze before implementation/timing. Windows x86_64
NTFS + WSL x86_64 ext4 on SSD E:. Same O3/fat-LTO/native CPU toolchain.
Apply lean-build scope: reuse canonical CAS/indexed put, packs, shared arena,
writer/reader guards, quota recovery, root bindings and generation fencing.

Research unit: immutable ordered path→semantic-entry index, with actual encoded
metadata for10k/1M/10M entries in CAS pages, bounded shared blob bytes. These are
not10M host files or unique blob payloads. Sorted synthetic generation is streamed
into pages; verify all persisted entries independently. Flat directory is the
large fixture. Logical paths up to1024 components /4096 ASCII bytes, exact case
with case-fold alias rejection, file/directory/symlink metadata and executable
bit; this index does not itself enforce every filesystem parent/traversal rule.
No live ingress, watcher or complete SourceFs/P02 claim.

Canonical compressed radix pages: folded path bytes encoded as nibbles, end
symbol ordered before nibble values; leaf<=128 entries, <=32KiB encoded payload,
<=64 distinct CAS refs. Branch stores maximal common prefix, ordered child slots,
counts and CAS refs, <=17 children. Leaf/branch choice follows canonical bounds;
delete collapses or compresses paths when required. Rebuild and any edit order
must produce the same root for the same map. Explicit heap stacks for depth1024;
no Rust/Python call-stack recursion in native construction/update/iteration.

Pending publication is bounded128 records /1MiB encoded bytes; intermediate
unbound pages may commit before the final head. Snapshot binding/head/generation
publish together only after all edits succeed. Interrupted attempts leave old
head and collectible candidates. One writer; no fairness/concurrent-writer claim.
Namespace-only quota profile may use up to4GiB with the existing Q/4 reserve and
Q/16 arena, constant8MiB SQLite cache after quota_configure (Store::open requests
32MiB, but the quota policy overrides it; temp_store=MEMORY and spill disabled).
Existing composition limits stay intact.
Report owned logical file lengths, never call this a physical-volume quota.

Before final timing: independent map/codec oracle; adversarial split/collapse,
same-root shuffled edit/revert, case/path/type errors, missing/corrupt objects,
generation ABA and stale publisher; fail before/after final publication and pack
faults; quota rejection/retry. Old views with8/16 readers, head changes, unbind,
GC/relocation, and fresh readers. Point adapter to existing action execution for
a small namespace; full SourceFs and arbitrary directory discovery stay open.

Scale: actual10k/1M/10M metadata, initial construction separated from edits.
Five serial blocks, host Windows then WSL, no concurrent build/copy/hash:

- k1 edits100 samples per inventory; k10/k100 five samples; k10k stress at least
  one measured batch per inventory (publish quota/failure if it cannot complete).
-100/1000 sequential snapshots and retained old-root checks; record written and
  retained bytes. Count actual page loads/staged pages/stack/pending-byte peaks.
-Full canonical rebuild control for an equivalent sparse edit, same input bytes,
  same store/durable publication; distinguish generated-input cost from live scan.
-Seek versus ordinal replay near the end, windows32/128/1024, checksum and counts;
  ordinal control deliberately scans preceding entries and remains byte bounded.
-Logical depth1/16/128/1024 separately; shared pages and edit visits1M→10M.

Native and process wall, process CPU where observed, ACK OS peak RSS, native
allocation counters, actual pack reads/writes and inventory. No1ms descendant
sampler: these index commands have no children; ACK peak is retained for every
completed measurement. Observer/journal work outside process timer is disclosed.
No device-cold claim. n5 p95=max; warm OS-cache/fresh-process context explicit.
Proposed P01 thresholds (not changed after measurement): warm single-small-edit
p95<=25ms and at most3× page visits for10× inventory unless level change explains
it. Report whether finite evidence meets these, without declaring full G1.

All failures/candidates/raw inputs preserved. Independent streaming audit checks
every entry at scale, canonical page identities/counts/order/refs, manifests and
raw statistics. Publish complete report/replay/RFC/ledger and all source/evidence
to the existing PoC branch. Native Mac/ARM, other full P01/P02 cases, owner-complete
RAM accounting, long-lived soak and production readiness remain separate gates.

Pre-timing correction: n2 qualified at128MiB, but its first4GiB scale seed was
rejected by the reused storage admission's1GiB guard. n3 extends that guard only
for a namespace/1 marker, keeping all other profiles capped at1GiB, and adds a
4GiB qualification. Failed n1 compile and n2 admission receipts are retained.
No timing threshold was changed. The actual configured SQLite cache above
corrects the initial protocol's mistaken inference from Store::open alone.

Control review during the first Windows scale run: full-rebuild-1 follows the
matching sparse edit in one store, so its changed pages already exist. Preserve
that useful warm-existing control, but do not call it equal starting state.
Add five serial matched pairs per inventory on two separately initialized,
identical stores; same new edit bytes, alternate operation order, compare roots,
record counts, pack lengths and namespace binding counts after each pair. Seed
cost is outside paired timing. Add five edit samples at each logical depth.
This supplement was specified after observing the early10k/1M timings, before
measuring the supplement; original thresholds and original samples remain.

Retention review during Windows history: the original store also retains all
stress roots/intermediate records. Add a separately measured fresh10M store with
exactly100 bound snapshots (initial+99 sparse sequential edits), point-read every
old root, full-stream audit of the final tree, and unique reachable record union.
Report both logical lengths and allocated file extents (Windows FileStandardInfo
AllocationSize; Linux st_blocks*512), including index/packs/policy/lock files.
Exclude global FS metadata/journal, SSD write amplification and host VHDX blocks;
this bounds the interpretation of the original<2x metadata-sharing target.
Specified before isolated measurements, after original100-snapshot checkpoint.
