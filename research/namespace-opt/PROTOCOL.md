# Namespace optimization: same-format n4/n5

Parent n3 / ea27b07. Preserve namespace/radix-v1, canonical records, bindings,
generation fencing, reader lifetime, quotas and O3/fat-LTO/native CPU settings.
Windows and WSL on E:-backed storage. No format migration or full SourceFs claim.

Observed n3: deep1024 p95 877.586/623.934ms, 13665 page() accesses and1011 staged
records; bulk10k sequential updates commit many intermediate unreachable pages.
Code mechanism: repeated collect_small at ancestors and per-key root construction.
The protocol is frozen before new native implementation and measurements.

n4: group edits by folded key, preserve within-key operation order/validation,
visit affected branches once and build final changed pages. Retain the original
sequential path as a control. A branch can only become a leaf when at most128
entries survive and its path-byte lower bound fits32KiB. If that is possible,
gather at most128 plus affected deleted keys and rebuild canonically; otherwise
join children without speculative collapse scans. Heap traversal stacks only.
Pending CAS publication remains128 records/1MiB. Blobs from overwritten requests
may remain unbound; report them separately from intermediate namespace pages.

n5: independently replace Record.id's repeated heap hex formatting/parse with
streaming SHA256 and stack-buffer lowercase hex, preserving the exact existing
identity byte stream. Compare against n4 to attribute this additional change.
Do not silently change pack/SQLite durability, cache or quota parameters.

Before final timings: repeat n3 qualification with each candidate; independent
map/codec oracle and exact n3 roots; mixed insert/delete/replace, delete+readd,
case-only rename via delete/readd, duplicate operations, invalid prefixes,
ref-limit splits/collapse, deep deletion/revert; stale heads, batch crashes,
quota retry, old readers and action/AC integration. Verify n5 identities across
all record kinds/data/ref bounds against the old implementation and Python.

Serial host campaigns, no concurrent build/copy/hash. Five blocks of depth
1/16/128/1024 and10k/1M/10M; k1/10/100/10000 updates. Same input bytes and base
root per variant; preserve raw process/ACK RSS/CPU/native timings. Record new
catalogue/pack bytes and reachable/unreachable records. Use fresh copies of the
same quiescent seed per measured case/block/variant; copying is outside timing.
Variant order rotates across blocks. Reads validate old/new roots; streaming
audit every entry of each final scale tree. Final-root publication stays atomic.

Warm OS cache/fresh process, no device-cold claim. n5 p95=max. Original25ms
single-small-edit criterion unchanged. Report improvement, failure or regression;
do not declare full P01/G1 from this narrower experiment. No new layout will be
introduced to hide a same-format depth failure. A new layout, if needed, is a
separate later decision with semantic rather than same-ID comparisons.

Keep all failed candidates/controls, produce full report/replay/RFC/ledger and
push to existing PoC branch. Logging applies to every action and publication.

Timing details fixed before timing: 240 edit samples per host (3 variants ×
5 blocks × (3 scales × 4 edit counts + 4 depths)). Each case gets its own
fresh clone, flushed before timing; one atomic head update from generation1.
No cross-case garbage accumulation. Seeds are produced once by n3 and fully
audited. Variant order rotates by block. Validate old/new sample lookups and
cross-variant IDs every case. After all timing, fully audit the nine final-block
k10000 scale trees and their entire catalogues/edges/retained-root reachability.
Record per-case file/record/pack growth, even for cases outside this full audit.
