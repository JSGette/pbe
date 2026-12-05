# Replay: native P04 scale on the selected SSD

Use the [preregistered protocol](PROTOCOL.md). Keep Windows and WSL timing
serial; both use the same physical E: NVMe. Full scratch directories must be
new. The two retained databases/staging sets are not committed to Git.

## Binary provenance

The campaign reuses `normal.worker` from
`research/recovery/results/{windows,wsl}-build-v2/build.json`. These are
optimized, immutable pbe-slice builds. Each result includes a complete copy
of its original build receipt/source snapshots and the binary SHA-256.
`run.py` checks the binary hash, copies it into the new scratch directory,
and checks it again. It does not silently use today's cargo target binary.

On the original hosts, the receipt's binary path is still available. On a
different host, restore that exact artifact or rebuild its **recorded source
snapshot** with the recorded toolchain, flags and lockfile, retaining the
new build receipt/hash and supplying it with `--build`. Adapt the artifact
path in a new receipt; never edit a published historical receipt. A rebuilt
artifact with a different hash is a new replication, not the original run.

Python needs `psutil` for the existing ACK observer. The fixture generator
uses Python's SQLite, independently of bundled SQLite in the Rust binary;
its version is recorded and preparation is excluded from native timing.

## Windows

From the repository, using the existing benchmark venv Python:

```powershell
python research/g2/run.py --host windows `
  --build research/recovery/results/windows-build-v2/build.json `
  --scratch E:\pbe-m0-20261205\g2\windows-replay-NEW `
  --output E:\pbe-m0-20261205\g2\receipts\windows-replay-NEW
```

Use `research/harness/run_logged.py` around campaign commands to preserve the
top-level journal. `run.py` writes append-only preparation and native command
receipts, plus a result file and source snapshots. A small `--pilot` run uses
depths 1/10/1000, 1000 unrelated records and 3 samples; it is not qualification.

## WSL

Keep fixture paths on ext4. The original Ubuntu VHDX is on E:, not C:.
Verify `findmnt -T` and physical VHDX placement on another machine.

```sh
/var/tmp/pbe-m0-20261205/venv/bin/python research/g2/run.py \
  --host wsl --build research/recovery/results/wsl-build-v2/build.json \
  --scratch /var/tmp/pbe-m0-20261205/g2/wsl-replay-NEW \
  --output /var/tmp/pbe-m0-20261205/g2/receipts/wsl-replay-NEW
```

Before 100M staging, the harness requires 80 GiB free and retains an 8 GiB
reserve. The original Ubuntu virtual capacity was increased from 256 GiB
with `wsl --manage Ubuntu --resize 512GB`, after idle-process verification and
WSL shutdown. That environment action is recorded; replay does not require
resizing an already adequate disk.

## Audit

Copy completed receipt directories into new `research/g2/results/...`
directories; leave graph/staging DBs on SSD. Run the independent audit:

```sh
python research/g2/verify.py \
  --result research/g2/results/windows-scale-v1 \
  --result research/g2/results/wsl-scale-v1 \
  --output /path/to/NEW-audit.json
```

The output must not already exist. The verifier is read-only with respect to
input receipts and needs no fixture DB or host binary. It verifies pinned
source content and raw commands, exact matrix/counts/census, expected failure
messages and statistics. It does not pretend that offline receipt verification
is a fresh benchmark or a fresh database-integrity scan.

`make_report.py` renders the original report from `results/summary.json`.
Preserve original raw data and use new directories for every replication.
True OS-cold behavior, large values and P03/P05 require separate protocols.
