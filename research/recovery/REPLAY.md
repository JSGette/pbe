# Recovery experiment replay

Use the repository root and the pinned Rust/C toolchain. Wrap every command with
`python research/harness/run_logged.py --action NAME -- ...`. Choose new result,
binary and scratch directories; never overwrite committed v1 failures or final
receipts. WSL DB/output/state paths use ext4 under `/var/tmp/pbe-m0-20261205`.

Prerequisites: successful [shared-memory study](../shared-memory/REPLAY.md) for
the immutable 1k graph, plus [unprotected workers build](../workers/REPLAY.md) for
the positive orphan control. Preserve the old binary hashes; using the newly
protected pair as the control changes the experiment.

```text
python research/recovery/prepare.py --output NEW_BUILD --bin-dir NEW_BINS
python research/recovery/run.py check --build NEW_BUILD/build.json --old-build OLD_WORKERS_BUILD/build.json --prior-study PRIOR_SHARED_STUDY --scratch NEW_SCRATCH --output NEW_CHECK
python research/workers/audit_outputs.py --result NEW_CHECK
```

Normal and lifecycle-probe binaries are distinct immutable outputs. Probe markers
exercise four death windows; normal binaries exercise three kills during file
delivery. The harness kills only processes it spawned/identified. Its old-version
control explicitly kills surviving owned children; protected success permits no
such cleanup. Failure receipts and partial outputs remain available for diagnosis.

After both hosts' checks/audits, run the following serially, Windows then WSL,
without builds/checks/other performance work overlapping. Five alternating pairs
use the same normal pair, same 8MiB aggregate cap, four jobs and fresh output paths.

```text
python research/recovery/run.py benchmark --build NEW_BUILD/build.json --old-build OLD_WORKERS_BUILD/build.json --prior-study PRIOR_SHARED_STUDY --scratch NEW_BENCH_SCRATCH --output NEW_BENCH --correctness NEW_CHECK/check.json
python research/workers/audit_outputs.py --result NEW_BENCH
```

For the committed versioned campaign:

```text
python research/recovery/verify.py --require-current-source
python research/recovery/make_report.py
```

The committed auditor selects versioned host result paths; adapt a separate copy
for fresh replay paths. Historical verification omits `--require-current-source`.
Run the global journal auditor alone with action `verify-evidence`. Final Git/API
publication receipts live outside the commit to avoid self-referential hashes.

Operationally, append `--recover-state ABSOLUTE_STATE_DIR` to the finite worker
CLI. Reuse that state directory across restarts, supply fresh job outputs and
replay the queue. Do not remove/replace state while any participant can run.
The supervisor constructs `--generation-file` and `--generation-id` for workers;
those flags must occur together. A stale ID is rejected before SQLite opens.
There is no automatic continuation from per-task completion checkpoints.
