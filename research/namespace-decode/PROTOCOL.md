# Namespace decode and allocation: frozen protocol

Parent e6799c0; Windows x86_64 and WSL Linux x86_64 on SSD E: and
E:-backed ext4. Native Mac/ARM remains owner-deferred. Log every action.
Retain O3/fat LTO, one codegen unit, panic abort, target-cpu=native and
existing native C flags. No new format, cache, checkpoint or durability policy.

Observed: n9a removes the reference-cardinality radix chain but deepest
unique-ladder lookup regresses. Hypotheses, in falsification order:
1. Repeated path/component validation dominates canonical re-encoding;
   name_valid allocates an uppercase String per component for reserved names.
2. Front-coded path expansion / entry allocation dominates instead.
3. Auxiliary reference reads dominate instead.

First prepare n9p from immutable n9a source, changing telemetry only. Add
nested phase scopes around decode, reference collection, entry reconstruction,
canonical re-encoding, leaf reference preparation, leaf encoding and path
validation. No per-component timer: it could dominate the short operation.
Qualify n9p with the complete existing 85-case / 306-native-call n9a suite
on both hosts before timing. Use the independent Python n9a oracle unchanged.

Pilot: five alternating-order fresh-fsynced-clone edit/lookup pairs at
unique ladder depth 1024, n9a vs n9p: 20 samples per host, 40 total.
Record all phase counts/times, native/OS time, CPU, RSS and Rust allocations.
Scopes overlap; never add nested intervals. Compare n9a/n9p to expose probe
overhead. Publish the entire pilot, not selected examples.

Only if path validation is >=50% of canonical decode and >=30% of native
lookup median on BOTH hosts, implement the narrowly scoped candidate:
replace the allocating reserved-name check with allocation-free ASCII
case-insensitive comparison while preserving the name/path contract.
Otherwise report the measured cause and do not implement this candidate.
Call optimized uninstrumented source n10a; the same instrumentation is n10p.
No timing-driven retuning after this candidate. Keep n9a as common-format
research control; this study cannot promote the n9a format over n6a by itself.

If the candidate proceeds, require the full 85-case suite for n10a/n10p on
both hosts, plus a native differential validator against the exact old code:
all ASCII strings of length <=2, exhaustive names over a fixed edge alphabet
through length 4, reserved stems/extensions and case variants, lengths around
128, Unicode/punctuation, and deterministic random names. Record actual count,
source hashes and compiler flags. Reject semantic differences.

Final frozen corpus per host: n9a/n9p/n10a/n10p, five rotating blocks.
- Shared and unique ladders at depth 1024: deepest edit and lookup.
- Flat unique 10k: last-key edit and lookup.
- Flat shared 1M: edits k=1/100/10000 and last-key lookup.
Thus 10 operations * 4 variants * 5 = 200 matrix samples per host.
Additionally 30 alternating pairs for deepest unique-ladder edit AND lookup,
uninstrumented n9a/n10a only: 120 tail samples per host. Total final 640,
plus 40 pilot = 680. Five-sample p95=max; 30-sample p95=nearest rank.
No broad 10M performance claim from the narrower regression controls.

Reuse only hash-verified immutable n9a seeds. Full independent audits of all
4 seeds and 16 final largest-k trees per host; native semantic scans must
agree. Every operation checks results; edits check old/new values and atomic
head. Same-format roots/stats must match all variants and both hosts.
Uninstrumented variants are authoritative for performance; profiled variants
explain mechanisms and estimate instrumentation overhead. Keep all outliers.
Hosts run serially; no builds/heavy I/O alongside timings. Native time includes
Store close; copy/fsync and verification lie outside the timed operation.

Keep the 25 ms deep-edit criterion unchanged. Rust allocations, process RSS
and pending-record bounds are different measurements. No full ByteBudget,
power-loss or physical-device-cold claim. CAS-only artifacts and local AC
remain; no output-base. Stop after the frozen evidence, independent archive
audit, full report, RFC v0.31/ledger update, non-force PoC push and GitHub
readback. Full G1/G2/M0 remain open unless their separate gates are proven.
