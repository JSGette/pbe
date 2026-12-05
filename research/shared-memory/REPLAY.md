# Joint record/SQLite replay

Run from the repository root with the pinned Rust/C toolchain and Bazel 9.3.3.
Use new scratch/output/binary directories; never overwrite committed v1 failures
or v2 results. WSL workload/store paths belong on ext4, Windows paths on NTFS.
Wrap commands in `python research/harness/run_logged.py --action NAME -- ...`.

```text
python research/shared-memory/prepare.py --output NEW_BUILD_RESULTS --bin-dir NEW_BINARIES
python research/shared-memory/run.py check --exe NORMAL --bazel BAZEL --scratch NEW_SCRATCH --output NEW_LEGACY
python research/shared-memory/run.py check --joint --exe NORMAL --bazel BAZEL --scratch NEW_SCRATCH --output NEW_JOINT
python research/shared-memory/run.py check --joint --probe --exe PROBE --bazel BAZEL --scratch NEW_SCRATCH --output NEW_PROBE
python research/shared-memory/run.py study --probe --exe PROBE --bazel BAZEL --scratch NEW_SCRATCH --output NEW_STUDY --correctness NEW_PROBE/check.json --prior-study PRIOR_PROJECTION_STUDY
python research/shared-memory/run.py benchmark --exe NORMAL --bazel BAZEL --scratch NEW_SCRATCH --output NEW_PAIRS --correctness NEW_JOINT/check.json --prior-study PRIOR_PROJECTION_STUDY
```

The prior projection study supplies immutable 1k/5k/10k SQLite stores and matching
manifest/oracle receipts. It must first be reproduced if its local scratch stores
are absent; see [projection replay](../projection/REPLAY.md). The new harness uses
SQLite backup to a private fixture and records the originating receipt hashes.
The native filegroup semantic identity and store schema remain unchanged.

Direct example, with 8MiB record plus 4MiB SQLite partitions under 12MiB:

```text
pbe-slice consume-bounded --db STORE --context CONTEXT --label //:bundle --out NEW_OUT --memory-budget 8388608 --cache-bytes 131072 --project-records --common-memory-budget 12582912 --sqlite-memory-budget 4194304
```

Flags are opt-in, valid only for consume-bounded/census, and must be supplied as
a pair. Existing `--memory-budget` retains its record-domain meaning. SQLite's
hard limit applies to this process's SQLite heap, not its Rust runtime or RSS.

After all correctness/study commands finish, time Windows then WSL serially,
with no builds/tests running concurrently. Normal perf binaries only; probe
allocation instrumentation is diagnostic. Keep stderr failures and partial files.
Only use fresh output paths; source stores and old roots remain recoverable.

```text
python research/shared-memory/verify.py --require-current-source
python research/shared-memory/make_report.py
```

Historical replay omits `--require-current-source` and audits saved snapshots.
The new verifier also replays the original v1 bounded OOM evidence. Earlier
projection/Bazel audits remain valid against their historic snapshots. Journal
audit runs under action `verify-evidence` after all other logged commands finish.
Final authorized Git/remote verification receipts live outside the commit to
avoid self-referential hashes.
