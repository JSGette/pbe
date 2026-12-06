# P01 namespace replay

Run from the repository root at this published commit. Keep all generated data
on a non-C: SSD. Windows reference root: `E:/pbe-m0-20261205/g2suite`; WSL ext4
root: `/var/tmp/pbe-m0-20261205/g2suite` on its E:-backed VHDX. Choose fresh output
names/roots; source and build directories are create-only.

The immutable n3 source is included in each evidence archive under
`build-n3/source`. Extract the archive to a new SSD evidence directory and build
that exact source with `research/g2suite/build.py --root ROOT --version n3
--source EVIDENCE/build-n3/source`. Reconstructing from the previous s3 source via
`prepare.py --root ROOT --version n3` is an alternative; it requires
`ROOT/build-s3/source`. Do not replace historical n1/n2 sources with current n3.

Use the same pinned Cargo.lock/Rust1.94.0 and toolchain described in the build
receipts; build.py selects O3/fat LTO/native CPU and the platform C flags. Native
CPU binaries must be rebuilt for another machine. Dependencies must be present
in the offline Cargo cache; psutil is needed by the Python ACK observer.

Run serially, never alongside another benchmark, build, evidence copy or hash:

```text
python research/namespace/qualify.py --root ROOT --version n3 --host HOST --name namespace-HOST-n3-qualification
python research/namespace/benchmark.py --root ROOT --version n3 --host HOST --name namespace-HOST-n3-benchmark
python research/namespace/matched.py --root ROOT --version n3 --host HOST --name namespace-HOST-n3-matched
python research/namespace/isolated.py --root ROOT --version n3 --host HOST --name namespace-HOST-n3-isolated
python research/namespace/catalog_audit.py --root ROOT --host HOST
python research/namespace/ns_summary.py --root ROOT --host HOST
```

HOST is `windows` or `wsl`. The two hosts share hardware; complete Windows timing
before WSL timing. Every native invocation/config/exit/ACK peak is recorded in
commands.jsonl and rows.json. Large JSON requests use a retained control file.
Expected failures exit2; intentional crash points exit86. Never discard an
unsuccessful candidate or rerun only slow samples. n1 compile failure and n2
first4GiB seed failure are intentionally archived.

Qualification uses its independent small-map/codec oracle. benchmark/matched
stream through every persisted entry for their full audits; catalogue audit
checks every locator/identity/reference/edge/binding and live reachable union.
These audits run outside timing. A Windows repeated verifier was accelerated by
caching small-map path symbols; this changes verification cost, not native code.

The n3 primary benchmark has1441 timing samples, then50 supplementary matched/deep
samples, plus100 isolated retention samples (initial+99 edits,100 bound roots).
The isolated case also measures allocated file extents and reads every old root.
Full-rebuild-1 is the original warm-existing control. Matched-edit and
matched-rebuild start with equal separately initialized CAS states, alternate
order and compare identical resulting roots/catalogue/pack sizes. n5 p95=max.
See PROTOCOL.md for the chronology of this supplementary control.

After both hosts finish, `collect.py --root ROOT --host HOST` packages
source/build/harness/control/receipt data; DB/packs and binaries remain on SSD
and are reconstructed by replay. Collection targets are create-only; preserve
the shipped archives separately before collecting a new run. `combine.py`
combines host summary/audit data directly from the archives, without local CAS
paths; use `--output NEW_FILE` for a new summary or `--check` to verify the shipped
summary against the shipped archives.

```text
python research/namespace/combine.py --check
python research/namespace/audit.py
python research/harness/verify_evidence.py
```

The global verifier must be invoked alone through the existing action logger
under the exact action name `verify-evidence`. Raw data timings are not expected
to reproduce bit for bit; canonical namespace roots and correctness oracles are.
No device-cold, full SourceFs, complete M0 or production stability claim follows
from a successful replay.
