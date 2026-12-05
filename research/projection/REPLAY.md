# Replaying projected records and Bazel comparison

Run from the repository root. Preserve all committed results: use new scratch,
binary and output paths for every attempt. WSL scratch/build targets must be on
its ext4 filesystem, not `/mnt/c`. Windows uses native NTFS and MSVC tooling.
Wrap every command with `python research/harness/run_logged.py --action NAME -- ...`.
Only `work/` or an explicitly owned scratch root may contain generated stores and
outputs. Do not remove unrelated Bazel caches/servers.

## Audit the published evidence

```text
python research/projection/verify.py --require-current-source
python research/bazel-comparison/verify.py --require-current-source
python research/bazel-comparison/verify_wall.py --require-current-source
python research/allocations/verify.py
python research/accounting/verify.py
python research/slice/verify.py
python research/projection/make_report.py
```

Without `--require-current-source`, snapshot audits remain usable after future
code changes. Historical allocation/accounting/slice campaigns use their own
immutable snapshots; a new native implementation cannot retroactively qualify
their results. Journal audit `research/harness/verify_evidence.py` must be run
under action `verify-evidence` after all other logged commands finish.

## Build and validate

```text
python research/allocations/build.py --test --probe
python research/projection/prepare.py --output NEW_BUILD_RESULTS --bin-dir NEW_BIN_DIR
python research/projection/run.py check --exe NORMAL --bazel BAZEL --scratch NEW_SCRATCH --output NEW_CHECK
python research/projection/run.py check --probe --exe PROBE --bazel BAZEL --scratch NEW_SCRATCH --output NEW_CHECK
python research/projection/run.py study --probe --exe PROBE --bazel BAZEL --scratch NEW_SCRATCH --output NEW_STUDY --correctness PROBE_CHECK/check.json
python research/projection/run.py benchmark --exe NORMAL --bazel BAZEL --scratch NEW_SCRATCH --output NEW_PAIRS --correctness NORMAL_CHECK/check.json
```

Rust 1.94.0, locked Cargo dependencies and pinned Bazel 9.3.3 are recorded in raw
logs. `build.py` applies the explicit O3/native C flags; profile perf supplies
fat LTO/one codegen unit/panic abort. Unit-test harness uses unwinding. Native CPU
artifacts are machine-specific. Do not time probe binaries or overlap campaigns.

## Bazel delivery comparison

```text
python research/bazel-comparison/build.py --copy-to NEW_MATERIALIZER
python research/bazel-comparison/run.py prepare --exe NORMAL --bazel BAZEL --materializer HELPER --scratch SCRATCH --output RESULTS --correctness NORMAL_CHECK/check.json
python research/bazel-comparison/run.py measure --exe NORMAL --bazel BAZEL --materializer HELPER --scratch SCRATCH --output RESULTS
python research/bazel-comparison/wall.py --exe NORMAL --bazel BAZEL --materializer HELPER --prepared RESULTS --original-scratch SCRATCH --scratch NEW_WALL_SCRATCH --output NEW_WALL_RESULTS
```

The first campaign retains sampled aggregate RSS and instrumented wall. The
registered [supplement](../bazel-comparison/WALL-PROTOCOL.md) measures separate
observer-free requests with blocking process wait. Both retain output parity and
the same normal binary/manifest. Windows then WSL, serially. Exact executed
arguments, environment overrides and receipts are in the [action journal](../activity/actions.jsonl)
and each result directory's commands.jsonl. Final commit/push/GitHub verification
uses external publication receipts to avoid self-certification recursion.
