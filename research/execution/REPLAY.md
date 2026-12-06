# Replay: source capture and real actions in shared CAS

Verify `evidence/{windows,wsl}.zip` against its manifest. Each archive preserves
e1/e2/e3 source/build snapshots, negative controls, correctness/regression suites,
serial benchmarks and exact harness snapshots. e3 is the final candidate.
Generated databases, packs and executable images remain on SSD and are replayable.

Use a fresh extraction and fresh version/fixture names; never overwrite evidence.
The immutable `build-e3/source` includes Cargo.lock, canonical c3 store/evaluator,
the new source/action adapter and reused OS containment. Build with the recorded
Rust1.94.0, libclang and native C/C++ toolchain. Python needs psutil. See
`research/g2suite/REPLAY.md` for offline dependency/tooling setup and
`build-e3/build.json` for environment/compiler receipts.

```text
python research/g2suite/build.py --root ROOT --version e3-replay --source EXTRACT/build-e3/source
python research/execution/proof.py --root ROOT --version e3-replay --name execution-proof-replay --host HOST
python research/composition/proof.py --root ROOT --version e3-replay --name execution-regression-replay --host HOST
python research/execution/bench.py --root ROOT --version e3-replay --name execution-bench-replay --host HOST
python research/execution/audit.py
```

ROOT is on E: for Windows; WSL uses its ext4 VHDX on E:, for example
`/var/tmp/pbe-m0-20261205/g2suite`. The final command verifies the **published
archives**; replay runs create new summaries under ROOT. To run historical harness
versions exactly, restore a suite's `harness/*.py` snapshot into a fresh clone's
`research/execution` (or `research/composition` for regression), preserving the
repository g2suite/slice observer imports. `prepare.py` reconstructs from c3 plus
the pinned original source validation, Plan and lifetime module; archived prepared
source avoids accidentally mixing a newer baseline into a historical replay.

Run Windows and WSL timing campaigns serially, without builds, hashing or bulk
copies in parallel. There are5 blocks;17 tiny real actions at jobs1/4/8, one-input
edits, unobserved edits,100 fresh-process exact reads, and separate captures of
16/256/1024 files. Timing uses no injected worker delay. The1ms observer records
file lengths and sampled aggregate descendant RSS in addition to parent peak RSS.
It adds overhead and cannot establish a hard aggregate memory bound. Fresh process
does not mean device-cold. Capture time is excluded from subsequent action-build
timings and explicitly reported separately.

The runtime is its own trusted leaf executable. Its binary SHA-256 is sealed into
context/action identity; binaries built on different hosts need not have identical
context IDs. Portable non-executable source snapshots and deterministic output
bytes are compared across hosts. A runtime mismatch rejects a miss; an already
published exact target can still be read without loading the runtime or plan.

`negative.py` targets preserved **e2** and deliberately demonstrates the old
incorrect acceptance of a missing action-definition record. Final e3 `proof.py`
requires failure for the same corruption. Do not treat the negative control's
successful process exit as correctness. Windows case collision, symlink creation
and POSIX execute-bit limits are recorded explicitly, not counted as passed tests.

Lifecycle hooks use exit86 at `execution_after_output`,
`execution_before_action_commit`, `execution_after_action_commit`, and
`execution_before_target_commit`. Interactive after-spawn probes kill only their
own disposable supervisor/leaf; held consumers reread actual old pack locators.
These are process-fault tests, not device power-loss or24h soak evidence.
