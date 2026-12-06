# Replay: minimal shared CAS / evaluator composition

Use the immutable source/build/harness snapshots in `evidence/windows.zip` or
`evidence/wsl.zip`. Verify the archive and per-file SHA-256 against its manifest.
The report uses c3; c1/c2 failures remain evidence, never overwrite their outputs.
`build-c3/source` is self-contained Rust source with pinned Cargo.lock. It includes
the original identity function and evaluator, plus the composition adapter.

Keep generated databases, packs, dependency cache, build outputs and WSL ext4
on SSD E: (Linux equivalent `/var/tmp/pbe-m0-20261205/g2suite`). Do not reuse a
previous fixture directory. Install Python + psutil, Rust1.94.0, libclang and
the native C/C++ compiler. The shared build helper expects its existing tooling
layout; consult `build-c3/build.json` and `research/g2suite/REPLAY.md` for setup.
The recorded Cargo build is offline, so its dependencies must already be cached.

Extract to a fresh directory, then run from the repository with ROOT adjusted:

```text
python research/g2suite/build.py --root ROOT --version c3-replay --source EXTRACT/build-c3/source
python research/composition/proof.py --root ROOT --version c3-replay --name composition-proof-replay --host HOST
python research/composition/boundary.py --root ROOT --version c3-replay --name composition-boundary-replay --host HOST
python research/composition/bench.py --root ROOT --version c3-replay --name composition-bench-replay --host HOST
python research/composition/audit.py
```

The audit above verifies the published immutable archives. A new performance
run produces its own `summary.json`, raw rows and samples in ROOT; it must not
replace the published samples. For exact historical harness replay use the
suite's `harness/*.py` snapshot while retaining repository `g2suite/runner.py`
and `slice/measure.py` import paths, or copy that snapshot into a fresh clone's
`research/composition` before running. Boundary and bench were authored after
the main proof snapshot; this order is explicit in the action journal.

Run timing campaigns serially, with no background builds, bulk copies, hashing
or other host benchmark. Do not equate fresh process with a cold disk. Every
exact timed invocation holds a real reader gate; its hook denies graph tables.
Each fixture has5 serial blocks ×20 fresh-process exact reads and5 miss builds.
Native/open/lookup/process time, OS RSS/I/O and Rust/native allocation estimates
are separate. The ACK observer adds overhead to full-process wall time.

Fault injection is `PBE_FAULT=<name>` with exit86. Published source exposes
`composition_after_seed`, `composition_after_eval`, pack write/sync,
before/after index commit and q4 relocation start/batch boundaries. The corpus
tests process death, not loss of device write caches or host power. Synthetic
SQLite tampering occurs only in disposable negative fixtures.

`prepare.py` is the recorded development/reconstruction transform from preserved
`build-v9/source` plus `research/quota/quota_storage.rs`. Replaying an archive's
already-prepared source avoids accidentally rebuilding against a newer baseline.
Use a unique version/name for all reruns. Never report a replay as the original.
