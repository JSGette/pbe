# Replay: lease synchronization and commit attribution

Use the [preregistered protocol](PROTOCOL.md) and [report](REPORT.md). Wrap
campaign commands in `research/harness/run_logged.py` to preserve the action
journal. Every run/output/bin directory must be new; never overwrite receipts.
Windows and WSL timing is serial because both use the same physical E: NVMe.
Do not build, copy or hash fixtures during a timed arm.

## Offline receipt verification

No database, binary, compiler, strace or platform-specific environment is
needed to verify the committed raw measurements with Python 3.11:

```sh
python research/lease-cost/verify.py \
  --matrix research/lease-cost/results/windows-matrix-v1 \
  --matrix research/lease-cost/results/wsl-matrix-v1 \
  --trace research/lease-cost/results/wsl-small-trace-v1 \
  --trace research/lease-cost/results/wsl-small-trace-v2 \
  --trace research/lease-cost/results/wsl-large-trace-v1 \
  --output work/lease-cost-audit-NEW.json
```

The archived audit has 20,494 checks. Reverification is not a new performance
measurement. `make_report.py` renders the report from the archived summary.
`verify_inputs.py --host windows|wsl --output NEW.json` additionally hashes
the retained original G2 fixtures and current diagnostic binary on that host,
and checks reversible instrumentation. It runs only after timing has finished.

## Prerequisites and provenance

Use Rust 1.94.0, the locked/offline Cargo dependencies, native linker and
Python with psutil for the ACK observer. See [G2 replay](../g2/REPLAY.md)
for fixture generation and original-reader provenance. This study reuses the
completed G2 pilot/scale receipts and their retained original databases.
It also uses the immutable normal worker in
`research/recovery/results/{windows,wsl}-build-v2/build.json`, not today's
default Cargo binary. Hashes are checked before copying/running it.

The diagnostic Store generator checks the original source SHA before exact
substitution. `build.py` snapshots all its inputs, sets the host-specific flags
and copies the binary to the supplied bin directory. Build receipts contain
the actual version output, command logs, environment and source/binary hashes.
`--profile perf` supplies O3/fat LTO/one codegen unit/panic=abort. Do not silently
substitute generic release flags or remove fsync/FULL for a replay.

These commands use retained paths on the original hosts. On another host,
restore the recorded source/artifact/fixture versions into a separate checkout
and make new path receipts. `run.py` uses the G2/recovery receipt paths in that
checkout; preserve published originals and record every adaptation. A rebuilt
binary or regenerated database is a new replication, not the original run.

## Windows: build and matrix

Run from the repository with Cargo/MSVC available and the benchmark Python:

```powershell
python research/lease-cost/instrument.py
python research/lease-cost/build.py `
  --target E:\pbe-m0-20261205\native-target `
  --output E:\pbe-m0-20261205\lease-cost\receipts\windows-build-NEW `
  --bin-dir E:\pbe-m0-20261205\lease-cost\bin-NEW
python research/lease-cost/run.py --host windows `
  --build E:\pbe-m0-20261205\lease-cost\receipts\windows-build-NEW\build.json `
  --scratch E:\pbe-m0-20261205\lease-cost\windows-matrix-NEW `
  --output E:\pbe-m0-20261205\lease-cost\receipts\windows-matrix-NEW
```

`run.py` copies the small and large original fixtures before measuring, checks
hashes, then rotates original/control/probe for five blocks on each copy.
Budget at least 13 GiB for one large copy plus receipts and free-space reserve.
Keep compiler objects and all new database/binary outputs on E:.

## WSL: build, trace and matrix

Use ext4 in the E:-hosted VHDX, not `/mnt/c` or `/mnt/e` for timed database
operations or trace output. On this host the persistent toolchain is configured
as follows; use the equivalents for a separate replication:

```sh
export RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup
export CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo
export PATH=/var/tmp/pbe-m0-20261205/cargo/bin:/usr/bin:/bin
python research/lease-cost/build.py \
  --target /var/tmp/pbe-m0-20261205/native-target \
  --output /var/tmp/pbe-m0-20261205/lease-cost/receipts/wsl-build-NEW \
  --bin-dir /var/tmp/pbe-m0-20261205/lease-cost/bin-NEW
```

Here `python` means `/var/tmp/pbe-m0-20261205/venv/bin/python` when not already
activated. Use strace 6.8 to reproduce the diagnostic syscall evidence. First
run the following with `pilot`/`small`, then with `scale`/`large`:

```sh
python research/lease-cost/trace.py \
  --fixture research/g2/results/wsl-pilot-v1/result.json \
  --build research/recovery/results/wsl-build-v2/build.json \
  --scratch /var/tmp/pbe-m0-20261205/lease-cost/small-NEW \
  --output /var/tmp/pbe-m0-20261205/lease-cost/receipts/small-trace-NEW
```

This copies and hashes the original fixture, then runs untraced/strace/untraced
warm-100 calls. Keep all three results; traced wall time is not a gate result.
Reuse only these campaign copies in the matrix, never the original G2 DBs:

```sh
python research/lease-cost/run.py --host wsl \
  --build /var/tmp/pbe-m0-20261205/lease-cost/receipts/wsl-build-NEW/build.json \
  --scratch /var/tmp/pbe-m0-20261205/lease-cost/wsl-matrix-NEW \
  --output /var/tmp/pbe-m0-20261205/lease-cost/receipts/wsl-matrix-NEW \
  --small-db /var/tmp/pbe-m0-20261205/lease-cost/small-NEW/graph.db \
  --large-db /var/tmp/pbe-m0-20261205/lease-cost/large-NEW/graph.db
```

Alternatively omit both `--*-db` options to make fresh copies. Archive completed
receipt directories byte for byte, excluding databases/binaries, then run the
offline verifier with their new paths. Publish all arms, errors and observer
effects. The script's `pass` means its checks succeeded, not that WSL met 1 ms
or that M0/P03/P05 were accepted.
