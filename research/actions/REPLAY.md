# Reproduce CAS-native executable action evidence

Run from the repository root with Python 3.11 + psutil and the pinned Rust/C
toolchains. Use a fresh output and scratch path for every invocation; existing
receipts are immutable. Wrap each command in `research/harness/run_logged.py`.

```text
python research/actions/prepare.py --output research/actions/results/HOST-build-NEW --bin-dir OWNED/BIN-NEW
python research/actions/run.py --build research/actions/results/HOST-build-NEW/build.json --output research/actions/results/HOST-check-NEW --work OWNED/CHECK-NEW --bazel BAZEL_9_3_3 --mode check
python research/actions/run.py --build research/actions/results/HOST-build-NEW/build.json --output research/actions/results/HOST-benchmark-NEW --work OWNED/BENCH-NEW --bazel BAZEL_9_3_3 --mode benchmark
python research/actions/verify.py --campaign research/actions/results/HOST-check-NEW --campaign research/actions/results/HOST-benchmark-NEW --output research/actions/results/audit-NEW.json
```

Windows needs its MSVC environment. WSL uses Ubuntu ext4 under
`/var/tmp/pbe-m0-20261205`, its own Rust/Cargo/venv paths, and Linux Bazel.
`build.json` pins exact compiler output, flags, source snapshots and normal/probe
binary hashes. The campaign independently snapshots harness/rule sources.
The audit can run offline on committed receipts; each campaign contains raw
stdout/stderr, SQLite row snapshots, output bytes/hashes and process identities.
No imported binary is committed; rebuilding need not reproduce its hash across
different toolchains/paths/hosts. Run host timing campaigns serially after checks;
do not overlap them with builds, audits or other benchmark processes.

Direct CLI: `pbe-actions --cas CAS --plan PLAN --workspace WORKSPACE --tool TOOL`;
resume: `pbe-actions --cas CAS --context CONTEXT`. Omitting `--cas` uses `.pbe-cas`.
Both forms always enable local AC. There is deliberately no `--out` coordinator
option. The companion tool's `--out` form exists only for the actual Bazel oracle;
native execution exclusively uses `--cas-root`. Returned roots are CAS digests.

The fixtures are synthetic and owned. Parent-kill and corruption tests intentionally
destroy only their private processes/data. Normal final publication is performed
by `publish.py`; commit/push/API receipts live outside Git to avoid self-hash loops.
