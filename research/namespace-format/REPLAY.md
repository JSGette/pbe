# Broad n6a/n11a comparison replay

Use a fresh SSD ROOT, recorded Rust 1.94.0, libclang 18.1.1 and Python/psutil.
Windows uses E:; WSL ext4 is on an E:-backed VHDX. Extract the two build source
directories from the evidence archive. Build.py retains O3/fat LTO, one codegen
unit, panic abort, incremental off, native CPU and recorded native C flags.
It refreshes copied source mtimes before Cargo to avoid stale target reuse.

```text
python research/g2suite/build.py --root ROOT --version n6a --source N6A_SOURCE
python research/g2suite/build.py --root ROOT --version n11a --source N11A_SOURCE
python research/namespace-refs/qualify.py --root ROOT --host HOST --version n6a --name namespace-refs-HOST-n6a-qualification
python research/namespace-prefix/qualify.py --root ROOT --host HOST --version n11a --name namespace-prefix-HOST-n11a-qualification
python research/namespace-format/preflight.py --root ROOT --host HOST
python research/namespace-format/benchmark.py --root ROOT --host HOST
python research/namespace-format/summarize.py --root ROOT --host HOST
python research/namespace-format/collect.py --root ROOT --host HOST
```

This campaign reused unchanged successful qualification, build binaries and
hash-verified namespace-refs seeds. n11a reads the existing n9a format; seed
lookup maps its version to n9a. Without the old seed manifest, fresh replay
generates equivalent seeds. Source/binary/qualification hashes must agree.
Destinations are create-only; preserve failures and use fresh paths on retry.

Run Windows and WSL timings serially, with no overlapping builds or heavy I/O.
The frozen corpus is 280 matrix plus 120 deep-tail observations per host.
Twenty-two seed and twenty-two final trees per host are fully checked against
the independent Python oracle and native semantic scan, including 10M entries.
All samples and outliers remain; copy/fsync and checks are outside native time,
Store close is inside, and OS process wall time includes launch.

After both hosts finish:
```text
python research/namespace-format/audit.py
python research/namespace-format/write_report.py
```

The audit independently recomputes every metric and checks receipts, source and
binary bindings, reused qualification, full-tree audit receipts, format mismatch
rejection and cross-host/cross-format semantic equality. update_docs.py is a
one-time RFC v0.32 -> v0.33 transition, not a benchmark step.

Existing native probe proofs for the candidate are in namespace-prefix and
namespace-decode. This broad comparison does not recount those checks as new.
Nested phases overlap. Logical disk bytes are not physical writes or VHDX
allocation; warm-host measurements are not device-cold. The conservative
selection rule in PROTOCOL.md is distinct from full RFC/G1/G2/M0 acceptance.
