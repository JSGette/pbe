# Namespace prefix validation replay

Use an SSD root, Rust 1.94.0, libclang 18.1.1 and the recorded Python/psutil
and native C toolchains. Windows data is on E:; WSL ext4 is E:-backed.
The build script retains O3, fat LTO, one codegen unit, panic abort,
incremental off and target-cpu=native; native C flags are in each build.json.
It refreshes copied source mtimes before Cargo to avoid stale target reuse.

Extract build-n10a/source and build-n10p/source from either evidence archive.
Build them under a fresh ROOT with research/g2suite/build.py. The replay uses
the unchanged namespace reference-page format and independent oracle.

```text
python research/g2suite/build.py --root ROOT --version n10a --source N10A_SOURCE
python research/g2suite/build.py --root ROOT --version n10p --source N10P_SOURCE
python research/namespace-decode/qualify.py --root ROOT --host HOST --version n10a --name namespace-decode-HOST-n10a-qualification
python research/namespace-decode/qualify.py --root ROOT --host HOST --version n10p --name namespace-decode-HOST-n10p-qualification
python research/namespace-prefix/prepare.py --root ROOT --version n11a
python research/g2suite/build.py --root ROOT --version n11a --source ROOT/namespace-prefix-source-n11a
python research/namespace-prefix/prepare.py --root ROOT --version n11p
python research/g2suite/build.py --root ROOT --version n11p --source ROOT/namespace-prefix-source-n11p
python research/namespace-prefix/validator.py --root ROOT --host HOST
python research/namespace-prefix/qualify.py --root ROOT --host HOST --version n11a --name namespace-prefix-HOST-n11a-qualification
python research/namespace-prefix/qualify.py --root ROOT --host HOST --version n11p --name namespace-prefix-HOST-n11p-qualification
python research/namespace-prefix/corruption.py --root ROOT --host HOST
python research/namespace-prefix/benchmark.py --root ROOT --host HOST
python research/namespace-prefix/summarize.py --root ROOT --host HOST
python research/namespace-prefix/tail_diagnostics.py --root ROOT --host HOST
python research/namespace-prefix/collect.py --root ROOT --host HOST
```

This campaign reused hash-verified immutable n10 qualification and n9a seeds;
fresh roots generate equivalent seeds if no previous namespace-refs manifest
exists. All destinations are create-only. Preserve failures, use a fresh path.

WSL rustc commands require RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup,
CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo and its bin directory on PATH.
Adjust for a different installation. Run hosts serially during timings.
After both hosts finish:

```text
python research/namespace-prefix/audit.py
python research/namespace-prefix/write_report.py
```

The audit checks archived sources, exact change boundaries, binary bindings,
receipts, differential proof, decoder injections, qualification, all metrics
and cross-host semantics. update_docs.py is a one-time RFC transition, not
a benchmark step. Nested phase intervals overlap. The 25 ms criterion and
separate G1/G2/M0 obligations remain unchanged.
