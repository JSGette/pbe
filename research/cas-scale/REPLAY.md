# Replay the CAS256 scale bridge

Use Python with psutil from the repository root. ROOT is
`E:/pbe-m0-20261205/g2suite` on Windows and
`/var/tmp/pbe-m0-20261205/g2suite` on the E:-backed WSL ext4 volume.
Directories are create-only. Preserve failed attempts. Large stores, sort runs
and binaries stay on E:. Native ARM/Mac is owner-deferred.

1. Restore immutable `build-b4/source` from the [budget evidence](../budget/REPLAY.md).
2. `python research/cas-scale/prepare.py --root ROOT --version sc2`
3. `python research/g2suite/build.py --root ROOT --version sc2 --source ROOT/cas-scale-source-sc2`
4. On each host:
   `python research/cas-scale/proof.py --root ROOT --host HOST --version sc2 --name cas-scale-HOST-proof-sc2`
5. On each host:
   `python research/composition/proof.py --root ROOT --host HOST --version sc2 --name cas-scale-HOST-composition-sc2`
6. On Windows only:
   `python research/cas-scale/corpus.py --root ROOT`
7. Windows campaign, then Windows large, then WSL campaign, then WSL large:
   `python research/cas-scale/campaign.py --root ROOT --host HOST --corpus CORPUS`
   and `python research/cas-scale/large.py --root ROOT --host HOST --corpus CORPUS`.
   Wait for each command to finish successfully before starting the next one.
8. For each host: `python research/cas-scale/collect.py --root ROOT --host HOST`.
9. `python research/cas-scale/audit.py` replays the archived receipts and writes
   `summary.json`; `python research/cas-scale/report.py` renders the report.
10. Run `python research/harness/verify_evidence.py` without concurrent logged
    commands. Publication receipts are external to their own Git commit.

CORPUS is `E:/pbe-m0-20261205/g2suite/cas-scale-corpus-sc2/corpus` on Windows,
and `/mnt/e/pbe-m0-20261205/g2suite/cas-scale-corpus-sc2/corpus` in WSL. Do not
copy the 8GB run/merge scratch into the space-constrained guest. Each host
builds and counts its own actual 100M-record SQLite CAS. The million-node
GC fixture is separate; the main inventory remains available for later work.

WSL builds require the established RUSTUP_HOME/CARGO_HOME under
`/var/tmp/pbe-m0-20261205` and its `cargo/bin` on PATH. The build receipts
preserve O3, fat LTO, one codegen unit, native CPU and native C optimization.
`sc1` is a retained Windows compile failure (`u64: FromSql`); `sc2` corrects
the SQL count decoding to i64. Only sc2 supports the numerical conclusions.

The standalone archive audit needs no Rust toolchain or large store. It checks
hashes, identical host sources and unchanged b4 kernel files, command pairing,
native/Rust/OS accounting, actual inventory counts, all matching sparse-demand
arms, 1.8M canonical query identities, million graph formulae and independent
million-link roots. Both ZIPs retain 9 actual 4MB query vectors per host. The
4GB sorted corpus and large databases stay on SSD; manifest and receipts are
published. Full corpus bytes are checked by SHA256; the fixture writer checks
each canonical record during ingestion. The smaller two-run corpus is also
fully recomputed by Python on both hosts.

Read `status: pass` as successful correctness/receipt replay. The RSS growth
gate and the 100k/s full-read reference are separate fields; a speed miss is
not turned into a pass by a successful process exit. Warmed reads do not
prove cold/device behavior. Query preload is outside `read_ns`; complete
native operation time and independent process RSS are retained. The Python
catalog oracle's memory is not the native evaluator's 512MiB budget.
