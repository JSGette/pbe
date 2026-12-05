# Reproduce allocation observation

Run from the PoC repository root. The prior [native replay](../slice/REPLAY.md)
and [optimized accounting replay](../accounting/REPLAY.md) pin Rust 1.94.0,
Python/psutil, Bazel 9.3.3 and the oracle flags. Windows needs MSVC; WSL needs GCC
and an ext4 scratch directory. Mac/ARM remain deferred. Use fresh output/scratch
paths; tools deliberately refuse to overwrite evidence.

## Build and validate

`build.py` applies explicit Rust O3, fat LTO, one codegen unit, native CPU and
the previously registered native C flags. Native host tuning makes these binaries
unsuitable as generic redistributable builds. The probe feature adds successful
Rust allocation-traffic observation and per-load validation; normal builds omit it.

```text
python research/allocations/build.py --copy-to work/allocations/normal.exe
python research/allocations/build.py --probe --copy-to work/allocations/probe.exe
python research/allocations/unit_matrix.py --output work/allocations/unit-replay
python research/allocations/observer_test.py --output work/allocations/observer-replay
python research/accounting/run.py check --exe work/allocations/normal.exe --bazel <bazel-executable> --scratch work/allocations/check-normal --output work/allocations/result-normal
python research/accounting/run.py check --exe work/allocations/probe.exe --bazel <bazel-executable> --scratch work/allocations/check-probe --output work/allocations/result-probe
python research/allocations/run.py --exe work/allocations/probe.exe --bazel <bazel-executable> --correctness work/allocations/result-probe/check.json --scratch work/allocations/study --output work/allocations/result-study
```

On Linux, use native executable names without `.exe`, native ext4 scratch and
`CARGO_TARGET_DIR`, and set the intended `RUSTUP_HOME`, `CARGO_HOME`, and `PATH`
when using the task-local Rust installation. The build helper retains the
documented rustc 1.94 Linux `dead_code` diagnostic-renderer workaround. Full
actual host commands, overrides and versions are in the [action journal](../activity/actions.jsonl).

The study regenerates all deterministic records; SHA-256 identities, input
manifests, actual Bazel oracle results, source snapshots, native binary hashes
and command outcomes are retained. The 38 synthetic decoder cases are not
claims about valid complete Bazel graphs. In particular, synthetic refs can
name absent records because the exercise is record decoding and integrity only.
The 1k/5k materialization cases do use complete producer-generated closures and
the real oracle, with the original source path quarantined before consumption.

## Audit published evidence

```text
python research/allocations/verify.py
python research/accounting/verify.py
python research/slice/verify.py
python research/harness/verify_evidence.py
```

Use the benchmark virtual environment for psutil imports. The new verifier
compares native source to current bytes. Earlier verifiers check their archived
source snapshots by default; `--require-current-source` intentionally fails
against later continuations, and can be used at their original commit.

The final check receipts are `windows/wsl-probe-check-v4` and
`windows/wsl-normal-check-v3`. Earlier versions remain unmodified. Unit tests
used the final native source; their harness snapshots predate the final observer
cleanup repair, which has its own 128KiB and killed-partial-output regressions.
These runs establish finite correctness and allocation observations. Concurrent
host/build runs and diagnostic overhead rule out treating their wall times as
a performance comparison. Earlier compiler-pair results remain historical.
