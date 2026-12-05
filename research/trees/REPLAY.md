# Replay source-tree evidence

Use fresh result/bin/scratch directories. Preserve old runs. Every command should
be wrapped in `research/harness/run_logged.py` with a descriptive action name.

```text
python research/trees/prepare.py --output research/trees/results/HOST-build-NEW --bin-dir OWNED/BIN-NEW
python research/trees/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-check-NEW --work OWNED/CHECK-NEW --bazel BAZEL_9_3_3 --mode check
python research/actions/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-regression-NEW --work OWNED/REGRESSION-NEW --bazel BAZEL_9_3_3 --mode check
python research/trees/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-benchmark-NEW --work OWNED/BENCH-NEW --bazel BAZEL_9_3_3 --mode benchmark
python research/trees/verify.py --campaign research/trees/results/HOST-check-NEW --campaign research/trees/results/HOST-benchmark-NEW --regression research/trees/results/HOST-regression-NEW --output research/trees/results/audit-NEW.json
```

The legacy-v1 integration check copies the closed CAS named by the original
`research/actions/results/windows-check-v3/cases/cold/receipt.json` or
`wsl-check-v2/cases/cold/receipt.json`. A new machine must first reproduce that
v0.14 campaign at its pinned commit and restore the closed CAS at the exact
absolute location recorded by the published receipt. The current fixture selects
that receipt path explicitly; a different machine/layout requires a deliberate
harness path adaptation, never rewriting archived receipts. Raw receipts alone
do not reconstruct an executable CAS. Do not silently skip this prerequisite.
Committed offline evidence can be audited without that state.

Native CLI:

```text
pbe-tree --cas CAS --op snapshot --workspace WORKSPACE
pbe-tree --cas CAS --op read --root ROOT_DIGEST --path src/a.txt
pbe-tree --cas CAS --op glob --root ROOT_DIGEST --path **/*.txt
pbe-actions --cas CAS --source-root ROOT_DIGEST --plan plan.json --tool tool.exe
pbe-actions --cas CAS --context CONTEXT_DIGEST
```

Quote glob arguments in shells that expand them. On Linux the fixture executable
is named `tool`; all plan/tool paths in source-root mode are logical snapshot
paths. Neither query nor action-source-root mode needs a workspace argument.
Windows uses the pinned MSVC environment; WSL uses its own Rust/Cargo/venv paths
and ext4 under `/var/tmp/pbe-m0-20261205`. Run timed hosts serially after checks.

The build pins native source, compiler/flags and binary hashes. Each campaign
pins its harness/oracle and preserves exact stdout/stderr, root rows, CAS object
hashes, metadata bodies and fault markers. Historical action audits now default
to pinned source snapshots; use `--require-current-source` only when intentionally
qualifying a current build. Final Git/push/API receipts live outside the repo.
