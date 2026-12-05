# Reproducing the bounded one-root session study

Read the [protocol](PROTOCOL.md) and [report](REPORT.md). Use new directories
for every build, fixture, correctness run and measurement. Never overwrite
published receipts. Wrap commands in `research/harness/run_logged.py` for the
outer action journal. Native command/IPC receipts are also appended separately.

## Offline verification

Python can audit the committed raw measurements without a compiler or DB:

```sh
python research/session/verify.py \
  --correctness research/session/results/windows-correctness-v1 \
  --correctness research/session/results/wsl-correctness-v1 \
  --matrix research/session/results/windows-matrix-v1 \
  --matrix research/session/results/wsl-matrix-v1 \
  --output work/session-audit-NEW.json
```

The audit checks archived source/build hashes, raw commands and IPC, matrix
completeness, binding/record SQL census and every response/release count. It
requires the measured binary to match the successful correctness binary.
It computes first/subsequent request and batch statistics separately. This
is receipt verification, not a fresh benchmark or a declaration of M0 pass.

## Native builds and correctness

Rust 1.94.0, locked offline Cargo dependencies, native linker, Python with
psutil. `build.py` sets O3/fat LTO/native CPU flags and records compiler output,
source snapshots and binary SHA. It imports the original Store unchanged.
Windows needs Cargo and MSVC available; all target/bin/scratch outputs use E:.

```powershell
python research/session/build.py --target E:\pbe-m0-20261205\native-target `
  --output E:\pbe-m0-20261205\session\receipts\windows-build-NEW `
  --bin-dir E:\pbe-m0-20261205\session\bin-NEW
python research/session/correctness.py --host windows `
  --build E:\pbe-m0-20261205\session\receipts\windows-build-NEW\build.json `
  --scratch E:\pbe-m0-20261205\session\correctness-NEW `
  --output E:\pbe-m0-20261205\session\receipts\windows-correctness-NEW
```

For WSL use ext4 paths under `/var/tmp/pbe-m0-20261205/session`, with the
VHDX on E:. The existing toolchain uses RUSTUP_HOME/CARGO_HOME under
`/var/tmp/pbe-m0-20261205/{rustup,cargo}`, with its `cargo/bin` on PATH, and
`/var/tmp/pbe-m0-20261205/venv/bin/python`. Change `--host` to `wsl`, build
output and bin paths accordingly. Do not use `/mnt/c` for timed DB/trace data.

There are 16 correctness scenarios per host. A deterministic Python identity
oracle checks seed roots independently of Rust serialization/hashing. IPC
barriers exercise admission before unbind+GC and cancellation; child kills
exercise committed and precommit lease recovery. Fresh small fixtures are
retained for inspection. Build-v1 failed compilation due to an immutable
borrow passed to the mutable SQLite authorizer; build-v2 fixes ownership.
Both failed source snapshots/logs remain in the repository.

## Measurements

Requires retained original small and large [G2 fixtures](../g2/REPLAY.md),
or a separately recorded regeneration. The historical G2 result paths are
read from `research/g2/results/{host}-{pilot,scale}-v1/result.json`. On another
host, adapt paths only in a separate replay checkout and preserve original
receipts. `run.py` makes fresh copies and verifies SHA; reserve at least 13 GiB
per host plus receipts/free-space reserve. Keep original DBs closed for writes.

```powershell
python research/session/run.py --host windows `
  --build E:\pbe-m0-20261205\session\receipts\windows-build-NEW\build.json `
  --correctness E:\pbe-m0-20261205\session\receipts\windows-correctness-NEW\result.json `
  --scratch E:\pbe-m0-20261205\session\matrix-NEW `
  --output E:\pbe-m0-20261205\session\receipts\windows-matrix-NEW
```

Use the analogous WSL paths and host after Windows has completed. Do not
copy, hash fixtures or compile while either measurement arm runs. Each matrix
contains 80 processes/22220 requests: two fixtures, four batch sizes, five
alternating blocks and two modes in the same binary. OS page cache is not
controlled. Results include all first requests, release costs and OS/SQLite
measurements, including any regression or noise at batch size one.

The original measured driver snapshot selected the successful correctness
receipt by host from the repository. The replay driver additionally accepts
`--correctness` and checks exact binary equality before starting. The offline
audit independently confirms that equality for the historical measurements.

Copy completed receipt directories byte for byte to new result locations;
keep databases/binaries on SSD. Run the offline verifier with those paths.
The session lifetime pins one root's reachable closure, has at most 1024
requests and has no idle deadline. The harness stores O(batch size) timing
samples. These measurements do not establish a general multi-root build gain,
a power-loss guarantee, cold-cache behavior or the standalone P04 latency gate.
