# Replay the native slice

Run from the repository root. Rust 1.94.0 and a native linker/C compiler are needed
for the bundled SQLite. Python needs psutil (the captured environment used 7.2.2).
Use the official Bazel 9.3.3 binary matching
[the lock](../../conformance/bazel-9.3.3.lock.json). No ambient bazelrc is used.

```text
cargo test --locked --release --manifest-path research/native/Cargo.toml --bin pbe-slice
cargo build --locked --release --manifest-path research/native/Cargo.toml --bin pbe-slice
python research/slice/check.py --exe NATIVE_BINARY --bazel BAZEL_BINARY --scratch NEW_SCRATCH --output NEW_CHECK_RESULTS
python research/slice/benchmark.py --exe NATIVE_BINARY --bazel BAZEL_BINARY --correctness NEW_CHECK_RESULTS/correctness.json --scratch OTHER_NEW_SCRATCH --output NEW_BENCH_RESULTS
```

Windows binary: `research/native/target/release/pbe-slice.exe`. Linux default:
`research/native/target/release/pbe-slice`; set CARGO_TARGET_DIR outside the checkout
when building on WSL ext4. Use new absolute scratch/output paths: the harness
refuses to overwrite prior evidence. Scratch data is retained for inspection;
workspace rename is restricted to that owned scratch root. The harness executes
the semantic oracle first, then correctness, then registered serial measurements.
The benchmark checks native binary and implementation source hashes against the
successful correctness receipt. Do not mix correctness from another build.

Consumer commands never accept a source workspace. Manual example after produce:

```text
pbe-slice produce --db store.db --workspace WORKSPACE --targets bundle
pbe-slice consume --db store.db --context CONTEXT_FROM_PRODUCER --label //:bundle --out NEW_OUTPUT
pbe-slice exact --db store.db --context CONTEXT_FROM_PRODUCER --label //:bundle
```

Every command needs flag values; `--ack`/`--hold` are harness-only synchronization
flags. Failpoints use PBE_SLICE_FAILPOINT and must only be set in owned test
processes. They terminate without unwinding; do not enable them in ordinary use.

Actual Windows/WSL build and invocation argv, environment overrides, raw stdout,
stderr and return codes are in [the action journal](../activity/actions.jsonl)
and each result directory's commands.jsonl. WSL state uses `/var/tmp` because
`/tmp` was observed to disappear across WSL lifetimes. Independent OS clocks have
skew; benchmark deltas use monotonic clocks.

To audit the published evidence without rerunning performance experiments:

```text
python research/slice/verify.py
python research/harness/verify_evidence.py
```

`summarize.py` recomputes retained summary.json from the two fixed authoritative
benchmark directories. New runs should be compared explicitly rather than
replacing these directories. Performance numbers are descriptive, with OS cache
left intact; no cold-cache or full-M0 qualification is implied.
