# Replay accounting and optimized builds

Run from the repository root with Rust1.94.0, native C compiler/linker, Python with
psutil7.2.2 and the locked Bazel9.3.3 binary. Full build argv/environment and
toolchain identity are in [the journal](../activity/actions.jsonl).

```text
python research/accounting/build_perf.py
python research/accounting/build_perf.py --test
python research/accounting/run.py check --exe PERF_BINARY --bazel BAZEL --scratch NEW_SCRATCH --output NEW_CHECK
python research/accounting/run.py benchmark --exe PERF_BINARY --bazel BAZEL --correctness NEW_CHECK/check.json --scratch NEW_OTHER_SCRATCH --output NEW_BENCH
```

PERF_BINARY is `research/native/target/perf/pbe-slice.exe` on Windows. The Linux
campaign uses CARGO_TARGET_DIR=/var/tmp/pbe-m0-20261205/native-target, so its binary
is `/var/tmp/pbe-m0-20261205/native-target/perf/pbe-slice`. Set the task-local
CARGO_HOME/RUSTUP_HOME/PATH as recorded in actual command receipts. Windows needs
MSVC; Linux uses GCC. The build helper sets RUSTFLAGS/CFLAGS only for its child
processes, does not change global compiler configuration, and logs them.

Linux leaf rustc uses `-A dead_code` to work around the retained diagnostic-renderer
ICE. Unit harnesses retain Cargo's unwind behavior even when profile.perf requests
abort; black-box checks exercise the actual abort-profile binary. Native CPU flags
produce host-specific binaries, not a portable distribution target.

To retain a release control, build with `cargo build --locked --release
--manifest-path research/native/Cargo.toml --bin pbe-slice` (use equivalent leaf
`cargo rustc ... -- -A dead_code` on this Linux toolchain). Run its correctness
checks before comparing builds:

```text
python research/accounting/compare_builds.py --release RELEASE_BINARY --perf PERF_BINARY --release-check RELEASE_CHECK/check.json --perf-check PERF_CHECK/check.json --bazel BAZEL --scratch NEW_SCRATCH --output NEW_COMPARISON
```

Use fresh scratch/result directories; overwriting evidence is refused. The
comparison requires the exact binary hashes in successful correctness receipts
and byte-identical native .rs implementation. Context data is generated once and
source workspace quarantined. No commands require the original source workspace
in a consumer.

For inspection without rerunning the benchmark:

```text
python research/accounting/summarize.py
python research/accounting/make_report.py
python research/accounting/verify.py
python research/slice/verify.py
python research/harness/verify_evidence.py
```

Summary/report rendering references the retained authoritative directories.
Historical slice verification checks captured source snapshots by default;
`--require-current-source` additionally demands the old implementation still
matches the checkout (expected to fail after this continuation). The accounting
auditor requires current final perf sources and verifies release as historical
controls. Do not silently replace published sample directories for future runs.

Manual bounded consumption and offline census:

```text
pbe-slice consume-bounded --db STORE --context CONTEXT --label //:bundle --out NEW_OUTPUT --memory-budget 8388608 --cache-bytes 131072
pbe-slice census --db STORE --memory-budget 8388608 --cache-bytes 131072
```

Census assumes retained bindings and no concurrent mutations. `--hold-decoded`
is a test barrier: it emits an event with live admitted records and waits on stdin.
Partial output after process kill/error is retained for diagnosis; no atomic-output
publication claim is made. The durable graph/root lifetime is a separate contract.
