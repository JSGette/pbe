# Worker admission replay

Use the repository root, pinned Rust 1.94.0/C toolchains, normal shared-memory v2
worker binaries and the successful prior 1k graph study. Reproduce the prior
[shared-memory campaign](../shared-memory/REPLAY.md) first if its local immutable
binary/store paths are absent. The store is copied with SQLite backup; output
hashes/providers use the prior actual Bazel 9.3.3 oracle.

Wrap commands in `python research/harness/run_logged.py --action NAME -- ...`.
Use new scratch, result and binary directories. Preserve all committed v1/v2
receipts; do not overwrite or normalize their bytes. Windows workload/output
paths use NTFS and WSL paths use ext4 under `/var/tmp/pbe-m0-20261205`.

```text
python research/workers/prepare.py --output NEW_BUILD --bin-dir NEW_BINS --prior-build PRIOR_SHARED_BUILD/build.json
python research/workers/run.py check --build NEW_BUILD/build.json --prior-study PRIOR_SHARED_STUDY --scratch NEW_CHECK_SCRATCH --output NEW_CHECK_RESULTS
python research/workers/audit_outputs.py --result NEW_CHECK_RESULTS
```

The check phase runs four cap cases, twelve invalid requests, five controlled
failure cases and post-interruption GC/replay. It verifies every successful
materialized artifact after elapsed-time capture. `audit_outputs.py` performs a
second host-local file reread and writes separate digest receipts without
changing the original case records. Run it once per fresh result directory.

After both hosts' correctness and audit pass, run timing serially, Windows then
WSL. Do not overlap builds, checks or other benchmark campaigns. Each campaign is
five rotations of three caps, four jobs per batch. Only normal allocator workers.

```text
python research/workers/run.py benchmark --build NEW_BUILD/build.json --prior-study PRIOR_SHARED_STUDY --scratch NEW_BENCH_SCRATCH --output NEW_BENCH_RESULTS --correctness NEW_CHECK_RESULTS/check.json
python research/workers/audit_outputs.py --result NEW_BENCH_RESULTS
```

For the committed campaign, from its repository checkout:

```text
python research/workers/verify.py --require-current-source
python research/workers/make_report.py
```

The committed auditor selects versioned Windows/WSL result paths; point a separate
copy at fresh replay directories when auditing a new campaign. Omit
`--require-current-source` for historical evidence. The first v1 output-ownership
failures stay in the audit. Journal verification runs alone under action
`verify-evidence`. Final Git/remote verification receipts live in the chat's
external outputs directory to avoid self-referential commit hashes.

The CLI accepts `--worker ABSOLUTE_EXE --request FILE --logs NEW_DIRECTORY` and an
optional `--cancel-file FILE`. Request fields are `total_bytes`, `record_bytes`,
`sqlite_bytes`, `timeout_ms`, and `jobs`. Each job has an absolute existing `db`,
`context`, `label` such as `//:bundle`, and a fresh absolute `out` path whose parent
exists. Example caps: R=2097152, S=2097152, T=8388608 allows two live workers.
This is finite trusted consumer supervision, not a general command runner.
