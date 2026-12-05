# Reproduction

Use a new empty result/scratch directory for each run. Scripts refuse to overwrite
case JSON. The checked-in configs contain the original machine paths; create a
local config with absolute paths to the verified Bazel and compiled binaries.

1. Install Python 3.11 (Windows) / 3.12 (Linux), Rust 1.94.0 and native C/C++ linker.
2. Create an isolated venv and `python -m pip install -r research/requirements.txt`.
3. `cargo build --locked --release --manifest-path research/native/Cargo.toml`.
4. Download the exact official Bazel 9.3.3 binary and verify the SHA-256 in
   [the lock](../conformance/bazel-9.3.3.lock.json). No ambient bazelrc is used.
5. `python research/poc/test_primitives.py`.
6. `python research/harness/campaign.py --config <local.json> --output research/results/<new-name> --scratch <new-empty-path>`.
7. `python research/harness/supplement.py --scratch <another-empty-path> --output research/results/<new-supplement>.json`.

`setup-linux.sh`/`build-linux.sh` document the actual WSL bootstrap. They are
machine-specific conveniences, not portable installers. Scratch databases are
on NTFS for Windows and ext4 `/var/tmp` for WSL; source on `/mnt/c` is not counted
as an ext4 source-tree performance benchmark. Current source includes the GC
index fix. To reproduce a historical case exactly, restore its four Python files
and protocol from [source-snapshots](source-snapshots/) by the hashes in its JSON;
do so in a separate checkout/scratch, not over newer evidence.

Use `research/harness/run_logged.py --action <name> -- <argv...>` around every
manual experiment command. `campaign.py` logs each worker itself. The logger
retains full stdout/stderr and records failures. Its timeout kills its immediate
child only; individual controlled subprocesses have their own deadlines. A
general descendant Job Object/process-group manager remains an M0 gap.

Use `archive_sources.py` to check measured source hashes; `summarize.py` computes
descriptive aggregates. The latter expects the original result directory names.
Five paired observations support only descriptive min/median/max; they do not
satisfy the RFC's >=10 paired runs or p95 qualification.

Do not treat the original P06 `seeds: 10000` field as independent trials: it is
10,000 sequential edits from one seed. Supplemental results contain 10,000
independent schedules, with ten edits per schedule and state reset between seeds.

The recorded process clocks are local to each OS. Journal append order and
monotonic durations are authoritative for ordering/duration; wall-clock UTC is
not a distributed clock synchronization proof. Never subtract Windows/WSL UTC
timestamps to derive latency.
