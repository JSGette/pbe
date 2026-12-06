# Broad namespace format comparison: frozen protocol

Parent d964175. Compare immutable n6a (retained common-format baseline) with
immutable n11a (front coding, bounded reference pages, allocation-free names
and validated complete-component prefix reuse). This measures the complete
candidate, not isolated codec effects. No native implementation change,
rebuild, checkpoint-policy change, output base or new cache in this slice.
CAS-only artifacts and default local AC remain. Windows x86_64 on E: and
WSL x86_64 on E:-backed ext4; Mac/ARM remains owner-deferred. Log every action.

Before timings, verify binary and every source hash, O3/fat LTO/native flags,
and reuse the exact archived successful qualification: n6a 72 cases/267 calls
and n11a 85 cases/306 calls per host. Do not count those 314 reused case records
as new tests. The new n11a path/name/corruption qualification was completed in
the preceding study. No semantic mismatch or unexpected native error allowed.

Frozen matrix per host: two variants, five alternating-order blocks.
- Shared and unique ladders at depths 64/512/1024: deepest edit and lookup.
- Directory chain depth 1024: deepest edit and lookup.
- Flat shared 10k/1M/10M entries: edits k=1/100/10000 and final-key lookup.
- Flat unique 10k: last-key edit and lookup.
28 operations * 2 variants * 5 = 280 matrix observations.
Additionally 30 alternating pairs for BOTH deep unique ladder1024 edit and
lookup: 120 tail observations. Total 400 per host / 800 combined.
All samples/outliers retained, no timing-driven reruns or candidate retuning.
Five-sample p95=max; 30-sample p95 uses nearest rank.

Hash-verify and copy immutable n6a/n9a seeds (n11a uses unchanged n9a format);
fresh replay may generate them. Audit all 22 seed trees and 22 final-block
largest-k trees per host against the independent format-specific Python model
and native full semantic scan. Total 88 full-tree audits. Every edit verifies
retained old and new values and atomic generation-2 head; lookup must preserve
store inventory. Require deterministic roots/counters within each version and
across hosts; IDs intentionally differ across formats. Semantic digests must
agree across all formats/hosts. Test both foreign-format rejection directions.

Native time includes Store close; launch wall time is separate. Clone/fsync,
verification and audits are outside timing. Hosts execute serially, with no
build/heavy-I/O overlap during timings. Record native/OS time, CPU, RSS, Rust
live/cumulative allocation, staged/decoded records, pack read/growth, logical
disk lengths, pending bytes and all available phase counters. Nested phases
overlap. These are warm-host namespace microbenchmarks, not full builds,
Bazel comparison, physical-device-cold, physical write amplification or
power-loss/owner-complete ByteBudget proof. Preserve original 25 ms criterion.

Predeclared conservative selection rule for this experiment (not a new RFC
acceptance rule): recommend n11a as the common research default only if all
correctness/audits pass, deep edit AND lookup medians improve on both hosts,
every matrix median is <=1.10x n6a, every matrix peak RSS <=1.25x n6a, and
deep-edit 30-observation p95 <=25 ms on both hosts. Otherwise retain n6a and
publish exact regressions/tradeoffs; keep n11a as qualified candidate. No
geometric-mean win may hide a failing workload. Native Mac/ARM and full
G1/G2/M0 remain open independently of this selection rule.

Stop after complete frozen corpus, independent archive audit, full report,
RFC v0.33/ledger, authorized non-force PoC push and GitHub hash readback.
