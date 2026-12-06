# Namespace canonical decoder replay

Use Python with psutil, recorded Rust 1.94.0 and libclang 18.1.1. Native build
and generated CAS directories belong on SSD E: (Windows), or E:-backed WSL
ext4. Extract historical build sources from the evidence archives and build
n6a/n11a/n11p with research/g2suite/build.py if immutable builds are absent.
Reproduce the namespace-format seeds/qualifications using its replay guide.

Windows examples below use `python`; use the recorded venv. WSL build commands
need this existing toolchain environment (not the default non-login PATH):

```text
env RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo PATH=/var/tmp/pbe-m0-20261205/cargo/bin:/usr/bin:/bin /var/tmp/pbe-m0-20261205/venv/bin/python research/g2suite/build.py ...
```

All output directories are create-only. Preserve failed attempts separately.
Hosts run serially; no concurrent heavy I/O or builds during timing.

```text
python research/namespace-lookup/diagnose.py --root ROOT --host HOST
python research/namespace-lookup/prepare.py --root ROOT --version n12a
python research/g2suite/build.py --root ROOT --version n12a --source ROOT/namespace-lookup-source-n12a
python research/namespace-lookup/prepare.py --root ROOT --version n12q2
python research/g2suite/build.py --root ROOT --version n12q2 --source ROOT/namespace-lookup-source-n12q2
python research/namespace-lookup/probe.py --root ROOT --host HOST
python research/namespace-lookup/qualify.py --root ROOT --host HOST --version n12a --name namespace-lookup-HOST-n12a-qualification
python research/namespace-lookup/preflight.py --root ROOT --host HOST
python research/namespace-lookup/benchmark.py --root ROOT --host HOST
python research/namespace-lookup/summarize.py --root ROOT --host HOST
python research/namespace-lookup/collect.py --root ROOT --host HOST
```

Wait for benchmark completion, including final full-tree checks, before
summarizing/collecting. The collector requires both completion and summary.
For fresh Windows replay without the retained failed n12q build, remove that
historical-only version from collect.py's archive list; it is not a benchmark
or acceptance dependency. Archived build-n12q source preserves the failure.

After both hosts finish:

```text
python research/namespace-lookup/audit.py
python research/namespace-lookup/write_report.py
```

Native n12q2 is proof-only and never timed. Native n12a has the same 12 phase
counters as n11a. No compiler fast-math or unsafe semantic weakening is used.
The protocol is fixed at 60 diagnostic and 600 final samples per host; no
outlier rejection or timing retry. Independent audit recomputes all metrics.
The docs updater is a one-time RFC v0.33 -> v0.34 publication operation.
