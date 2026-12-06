# Namespace decode / validator replay

Use a fresh SSD root and the recorded Python/psutil, Rust 1.94.0, libclang
and native toolchain. Windows uses E:; WSL ext4 is on an E:-backed VHDX.
Build profile is O3/fat LTO, one codegen unit, panic abort, incremental off,
target-cpu=native; C flags /O2 /Ob3 /arch:AVX2 or -O3 -march=native -mtune=native.
The build runner refreshes source mtimes before Cargo to avoid stale reuse.

Extract build-n9a/source from an evidence archive to N9A_SOURCE. Build the
control, then prepare/build n9p (telemetry only):

```text
python research/g2suite/build.py --root ROOT --version n9a --source N9A_SOURCE
python research/namespace-decode/prepare.py --root ROOT --version n9p
python research/g2suite/build.py --root ROOT --version n9p --source ROOT/namespace-decode-source-n9p
python research/namespace-refs/qualify.py --root ROOT --host HOST --version n9a --name namespace-refs-HOST-n9a-qualification
python research/namespace-decode/qualify.py --root ROOT --host HOST --version n9p --name namespace-decode-HOST-n9p-qualification
python research/namespace-decode/benchmark.py --root ROOT --host HOST --pilot
python research/namespace-decode/summarize.py --root ROOT --host HOST --pilot
```

The pilot can reuse an existing namespace-refs seed manifest after original
and copy hashes match; otherwise the native control generates its seed.
This study reused the immutable prior n9a qualification and binary; a fresh
replay runs that qualification. Preserve all failed attempts in distinct
paths. Build and campaign destinations are create-only.

After BOTH hosts meet the fixed pilot gate, prepare/build n10a and n10p as
above, and run their complete qualification with namespace-decode/qualify.py.
Then run the differential validator on each host:

```text
python research/namespace-decode/validator.py --root ROOT --host HOST
python research/namespace-decode/benchmark.py --root ROOT --host HOST
python research/namespace-decode/summarize.py --root ROOT --host HOST
python research/namespace-decode/collect.py --root ROOT --host HOST
```

WSL commands need RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup and
CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo, with its bin directory on PATH.
Use the corresponding paths for a different installation. The validator
compiles exact old/new functions extracted from build-n9a and build-n10a;
its counted allocator proves no candidate allocations for the full corpus.

Run hosts serially during timings, with no build/heavy I/O overlap. Final
matrix: 200 samples per host; uninstrumented deep edit/lookup tails: 120.
Pilot adds 20 per host. Uninstrumented n9a/n10a establish performance;
n9p/n10p expose phases and instrumentation overhead. Every sample is retained.
Native time includes Store close; OS time includes process launch. Copy/fsync,
point-value validation, head checks and full audits lie outside native time.
These are warm-host measurements, not physical-device-cold tests.

After both hosts finish:

```text
python research/namespace-decode/audit.py
python research/namespace-decode/write_report.py
python research/namespace-decode/update_docs.py
```

update_docs.py is a one-time RFC v0.30 to v0.31 publication transition, not
part of benchmark verification. Archives include exact adapted runners,
frozen harnesses, builds, controls/stdout, probe source and receipts; support
scripts preserve the reused independent oracle. Physical packs, SQLite files
and executables remain on SSD and are reproducible, not embedded in Git.

Nested scopes overlap. path_validation includes all path_valid calls,
including the requested key; its ratio to canonical decode is diagnostic,
not an exclusive partition. Never sum it with decode_canonical or leaf_entries.
Rust allocation counts/bytes, live memory, OS RSS and pending limits differ.
The 25 ms criterion and all separate G1/G2/M0 obligations remain unchanged.
