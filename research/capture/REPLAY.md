# Replaying source ingress and immutable edits

Use the pinned commit linked from the report. Large sources, targets, CAS packs,
databases and fixtures belong on SSD E: (WSL ext4 VHDX is on E:). Do not use C:
for generated datasets. Requirements/toolchain setup are inherited from
[the native campaign](../g2suite/REPLAY.md) and [e3](../execution/REPLAY.md).
Rust1.94.0, libclang18, MSVC/GCC13, Python with psutil; Cargo.lock is archived.

Every output/source/build directory is create-only. Choose a new version/name
for replay; do not overwrite historical sources, logs or timings. No benchmarks
run concurrently across Windows/WSL, builds, archive collection or hashing.

Current s3 reconstruction requires the exact parent `build-e3/source` in ROOT
(available in the previous execution evidence archive). From the repository:

```text
python research/capture/prepare.py --root ROOT --version s3-replay
python research/g2suite/build.py --root ROOT --version s3-replay --source ROOT/capture-source-s3-replay
python research/capture/qualify.py --root ROOT --version s3-replay --host HOST
python research/capture/paired.py --root ROOT --version s3-replay --name capture-HOST-paired-s3-replay --host HOST
```

On Windows ROOT is `E:/pbe-m0-20261205/g2suite`, HOST is `windows`.
Use `python -X utf8` and the psutil venv. WSL ROOT is
`/var/tmp/pbe-m0-20261205/g2suite`, HOST is `wsl`; invoke through `wsl -d Ubuntu --`.
Its Rust environment is:

```text
RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup
CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo
PATH=/var/tmp/pbe-m0-20261205/cargo/bin:/usr/bin:/bin
```

Build.py supplies native CPU, O3/fat LTO/1 codegen unit/no incremental/abort,
and the recorded C/C++ optimization flags. It uses the shared offline target
cache and emits build command/version/source/binary SHA receipts. A candidate
binary digest is host-specific and enters action identity; source snapshots
contain only the canonical source tree and therefore match across hosts for
the portable fixture.

For exact historical s1/s2/s3 source, extract `build-VERSION/source` from the
appropriate archive and pass it to build.py with a fresh version name. Preserve
the archived harness in each `capture-HOST-*/harness` as the authority for that
run; it records intermediate harness revisions. Current proof includes the s2
transport fix; s1 deliberately fails the oversized argv tests. Run negative.py
without `--fixed` on s1 to reproduce the depth65 directory-move defect and with
`--fixed` on s2/s3 to prove explicit rejection. s3 keeps the reference publication
algorithm behind the request field `reference_put=true` for paired controls.

The full s2 matrix used bench.py before the paired follow-up. Both hosts finished
all615 native calls/495 timing samples. Windows summary initially failed on
missing sampled tree RSS; WSL then imported a same-named older summary module.
Raw samples were retained and summarized without remeasurement. Use the unique
`capture_summary.py --out CAMPAIGN --host HOST` when `summary.json` is absent.
The exact Windows postprocessor is retained under the campaign's `postprocess/`;
the initial WSL harness contains its same source as `summarize.py`. Current
capture_summary.py also supports s3 ID counts without changing s2 quantiles.

The separate paired s3 run has240 samples and320 native calls per host. Its
five blocks rotate reference/indexed order. In each mode: inventories16/1024,
fresh imports at batch64/256, five1-file and five16-file edits per fixture.
Control-file creation (>16k-character JSON) is outside the process timer;
bounded native control-file reading is inside. Source edits read no workspace.

Audit only (no rebuild or measurements):

```text
python -X utf8 research/capture/audit.py
```

It checks ZIP manifests, source/build/provenance/control hashes, both proof
generations, depth negative/fix controls, the mixed-live scan counterexample,
quotas, byte/record bounds, sample/ACK correspondence, metric missing counts,
quantiles, reference selection, ID counters and independent sequential roots.
It produces summary.json. Report regeneration uses write_report.py.

Archive collection is create-only:

```text
python research/capture/collect.py --root ROOT --host HOST
```

The archives omit generated DB/packs/binaries; all inputs, source codecs,
build manifests, control JSON, fixture generators and command receipts are
retained. Inspect commands.jsonl/raw rows for errors, not just status summaries.

Interpretation:35 positive source/bounds/fix case records plus1 explicitly
confirmed live-capture limitation per host;34 action regression records (3
explicit Windows capability limitations),34 numeric groups. Two identical live
scans are not an atomic source snapshot. v2 explicit edits are CAS-only and
generation-fenced, while importing an uncooperative workspace remains best effort.
Directory rename, full SourceFs/watchers,1M/10M namespace qualification, native
Mac/ARM, device-cold/power-loss and production stability remain unqualified.
