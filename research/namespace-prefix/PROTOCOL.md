# Namespace prefix validation: frozen protocol

Parent 6144d1e. Windows x86_64 on E: and WSL x86_64 on E:-backed ext4.
Keep O3/fat LTO/native CPU flags. Native Mac/ARM remains owner-deferred.
Log all actions; preserve failed attempts. No format, CAS/AC, checkpoint,
durability, output-base or 25 ms acceptance-policy change.

Evidence before implementation: n10p path validation remains 12.658/13.547 ms
of 18.202/17.081 ms deepest lookup on Windows/WSL. leaf already computes an
exact byte common prefix for front coding, but Entry::validate rescans every
component. Reuse validation only for complete components ending with a slash
inside that exact common prefix of the immediately previous accepted path.
Keep the changed component and suffix fully validated; retain global byte and
component-count bounds and all metadata/order/canonical-byte checks.
A private per-leaf vector of component boundaries is reset for each leaf.
No validation is reused across leaves, snapshots, failed leaves or raw stored
front-code lengths. The common prefix is recomputed from reconstructed strings.

n10a/n10p are immutable unprofiled/profiled controls. n11a/n11p change only
namespace.rs; n11p retains exactly the existing phase scopes and adds the
same path_validation scope around the new private validator. Factor metadata
validation once rather than duplicate its invariants. No timing-driven retuning.

Before timing: complete existing 85-case/306-call qualification for n11a/n11p
on both hosts. Reuse archived successful n10a/n10p qualification. Additionally
compile exact old and new native path validators into a differential stream
probe, checking identical Result values including error text. Cover exhaustive
short ASCII paths, pair transitions, separators, reserved names, Unicode,
128-byte names, 4096-byte paths, 1024-component bounds, shared-prefix partial
components and 200000 deterministic random transitions. Reset candidate state
after any failure, matching leaf-abort semantics. Count component validations
on the depth-1024 ladder independently of timers. Reject any semantic mismatch.
Exercise malformed canonical leaves through the real native decoder for both
new variants, including shared-prefix invalid names and depth/length bounds.

Frozen performance corpus: four variants, five rotating blocks, shared and
unique ladders depth 1024 (edit/lookup), flat unique 10k (edit/lookup), flat shared
1M (k=1/100/10000 edit plus lookup): 200 samples per host. Add 30 alternating
n10a/n11a pairs for deep unique edit AND lookup: 120 samples per host.
640 total, all samples retained. Unprofiled pairs decide performance; profile
scopes overlap and are diagnostic. Five-sample p95=max; 30-sample p95 nearest rank.
Native time includes Store close; launch time separately; clone/fsync and checks
outside timing. Serial hosts, no overlapping builds/heavy I/O during timing.

Reuse hash-verified immutable n9a seeds (same format). Independent full audits
of four seeds and sixteen final trees per host; native semantic scans must
agree. All variants/hosts must have equal roots, values and structural counters.
Every edit checks retained old values and new atomic head; lookup leaves store
inventory unchanged. Measure OS RSS, Rust live/cumulative allocations and
bounded pending state separately. These are warm-host namespace microbenchmarks,
not full builds, Bazel comparison, physical-cold, power-loss or ByteBudget proof.

Adopt the local candidate only if differential and full correctness pass and
deep unprofiled edit/lookup medians improve on both hosts without >10% median
regression in the five-observation controls; otherwise retain/report candidate.
Keep n6a common-format decision and separate G1/G2/M0 gates open. Stop this
slice after complete archives, independent audit, report, RFC v0.32/ledger,
non-force PoC push and GitHub readback.
