# Same-format namespace optimization replay

Use a fresh SSD root, Python with psutil, Rust1.94.0 and the pinned offline Cargo
dependencies/toolchain in the build receipts. Windows used E: NTFS; WSL ext4
resides in an E:-backed VHDX. Both hosts share hardware; execute them serially.

The evidence archives contain exact build-n3/n4/n5/source trees. Build those
sources with `research/g2suite/build.py --root ROOT --version VERSION --source
EXTRACTED/build-VERSION/source`. This selects O3/fat LTO/one codegen unit/native
CPU and platform C optimization flags. Native-CPU binaries require rebuilding
on another CPU. To reconstruct n4/n5 from n3 instead, use:

```text
python research/namespace-opt/prepare.py --root ROOT --version n4
python research/namespace-opt/prepare.py --root ROOT --version n5 --fast-identity
```

Then build each generated `ROOT/namespace-opt-source-VERSION`. Source/build
and campaign directories are create-only. Preserve original evidence rather
than replacing it with a replay. Run each command to completion in this order:

```text
python research/namespace-opt/qualify.py --root ROOT --version n4 --host HOST --name namespace-opt-HOST-n4-qualification
python research/namespace-opt/qualify.py --root ROOT --version n5 --host HOST --name namespace-opt-HOST-n5-qualification
python research/namespace-opt/benchmark.py --root ROOT --host HOST
python research/namespace-opt/catalog.py --root ROOT --host HOST
python research/namespace-opt/summarize.py --root ROOT --host HOST
python research/namespace-opt/collect.py --root ROOT --host HOST
```

HOST is windows or wsl. Do not run builds, copying, hashing, another campaign
or audits alongside native timings. The benchmark makes n3 seeds once, verifies
every entry, hashes the quiescent seed, then makes and fsyncs a separate clone
outside each edit timer. It retains all 240 samples, including slow ones, and
rotates variant order in five blocks. No sample reruns or exclusions.
Each sample publishes generation2 and verifies old/new snapshots. After timing,
it fully scans the nine final-block bulk trees. catalog.py then reads all their
records and validates locators, identities, edges, bindings and reachability.

Expected rejection/crash exits2/86 remain in native receipts. Each invocation,
config/control file, stdout, ACK OS peak, process CPU/wall and file inventory is
retained. DB/packs/binaries stay on SSD; the archive carries the exact source,
build/harness/control/receipt data needed to reproduce them. No device-cold or
host physical-volume amplification claim. File-length growth excludes global
filesystem journal, compression, allocation granularity and VHDX blocks.

After both hosts: `python research/namespace-opt/audit.py` verifies archive,
source and harness hashes; command pairing; timing/RSS bindings; every aggregate;
and equal roots across variants/hosts. It is also usable offline against shipped
archives. `python research/namespace-opt/write_report.py` renders the report and
combined summary from host summaries. Publication receipts stay outside the Git
commit; `publish.py --outputs OUTPUTS` commits and pushes the authorized PoC branch.

See [protocol](PROTOCOL.md), [report](REPORT.md) and [M0 gates](../M0-GATES.md).
