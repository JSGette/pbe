# Replay: bounded distinct-root pin groups

Use the [preregistered protocol](PROTOCOL.md) and [report](REPORT.md). Keep
all old receipts unchanged. Wrap campaign commands in
`research/harness/run_logged.py`; native commands and IPC are also recorded.

## Offline audit

No database, binary or native toolchain is required to audit archived evidence:

```sh
python research/multipin/verify.py \
  --correctness research/multipin/results/windows-correctness-v1 \
  --correctness research/multipin/results/wsl-correctness-v1 \
  --matrix research/multipin/results/windows-matrix-v1 \
  --matrix research/multipin/results/wsl-matrix-v1 \
  --output work/multipin-audit-NEW.json
```

It checks independent canonical root/group IDs, cross-host parity, source and
compiler snapshots, raw stdout/IPC, cleanup/retention claims, the full rotated
matrix, fresh metadata publication and complete lifecycle costs. A verification
pass does not assert a fresh benchmark or standalone P04/M0 acceptance.

## Build and correctness

Rust 1.94.0, offline locked dependencies, native linker and Python with psutil.
The build driver sets O3/fat LTO/one codegen unit/native CPU and C optimization
flags, records actual compiler stdout/stderr and source/binary SHA. The
original Store is included textually unchanged; `group.rs` adds a type in that
module to reuse private lease primitives, not a copied/reimplemented Store.

Windows examples, from the checkout with Cargo/MSVC on PATH:

```powershell
python research/multipin/build.py --target E:\pbe-m0-20261205\native-target `
  --output E:\pbe-m0-20261205\multipin\receipts\windows-build-NEW `
  --bin-dir E:\pbe-m0-20261205\multipin\bin-NEW
python research/multipin/correctness.py --host windows `
  --build E:\pbe-m0-20261205\multipin\receipts\windows-build-NEW\build.json `
  --scratch E:\pbe-m0-20261205\multipin\correctness-NEW `
  --output E:\pbe-m0-20261205\multipin\receipts\windows-correctness-NEW
```

WSL uses ext4 under `/var/tmp/pbe-m0-20261205/multipin`, with the VHDX on E:.
The retained toolchain uses RUSTUP_HOME/CARGO_HOME at
`/var/tmp/pbe-m0-20261205/{rustup,cargo}`, `cargo/bin` on PATH and
`/var/tmp/pbe-m0-20261205/venv/bin/python`. Use host `wsl` and corresponding
ext4 paths. Keep compiler targets, binaries and databases off C:.

Correctness has 27 cases per host: independent disjoint roots, count/key/read
bounds, admission/rebind/integrity errors, an admission/unbind/GC barrier,
cancellation, shared ownership and retained incoming references, plus six
crash boundaries. It retains all small DBs and append-only raw command/IPC
receipts. Full SQLite integrity/FK checks and zero-count/orphan-file checks
are executed after cleanup. Process death is not a host-power-loss test.

## Paired timing

Reuse original [G2 input databases and receipts](../g2/REPLAY.md), which are
copied and SHA-verified before timing. A new copy receives 1024 deterministic
distinct target roots pointing to the existing deepest G2 root. The fixture
generator and timing code use the same binary but separate commands; fixture
publication is excluded from lookup timing and its receipt is retained.

```powershell
python research/multipin/run.py --host windows `
  --build E:\pbe-m0-20261205\multipin\receipts\windows-build-NEW\build.json `
  --correctness E:\pbe-m0-20261205\multipin\receipts\windows-correctness-NEW\result.json `
  --scratch E:\pbe-m0-20261205\multipin\matrix-NEW `
  --output E:\pbe-m0-20261205\multipin\receipts\windows-matrix-NEW
```

Run the corresponding WSL command only after Windows timing ends; both use
the same physical SSD. Do not copy, hash fixtures or build during measurements.
Every output/scratch directory must be new. Reserve at least 13 GiB for each
large DB copy plus free-space reserve and receipts. On another host adapt
historical artifact/fixture paths only in a separate replay checkout, preserve
the published originals and record the adaptation as a new replication.

The correctness receipt must match the measured binary exactly. Each host
produces 80 timed processes/22220 root responses, plus two separately recorded
seed commands. For N=1/10/100/1000, five blocks alternate baseline and group.
Each timed group publishes new membership metadata and reclaims it on close.
Before each arm an indexed check proves the group record absent; fresh-publish
SQL census and the postcondition independently verify the same lifecycle.

Copy completed receipt directories byte for byte to new result locations;
keep databases/binaries on E:/ext4. Audit them with the command above.
`verify_inputs.py --host windows|wsl --output NEW.json` additionally hashes
the retained original G2 inputs and matches current compiled code/binary; run
it after timing. `make_report.py` renders the archived summary.

First-result time includes the whole group's admission/publication and the
first root get. Per-member get time is service time, not each request's latency
from batch submission. Full batch includes original release plus bounded
group-record reclaim; full inventory/closure GC remains separate. Report the
extra first-result delay and N=1 regressions, memory/sample overhead and cache
conditions together with throughput gains. None of these synthetic results
defines a global build phase or a production batching policy.
