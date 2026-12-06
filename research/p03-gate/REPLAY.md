# Reproduce the P03 mandatory-gate follow-up

Run hosts serially. All generated stores/builds belong on SSD E: (Windows)
and the E:-backed WSL ext4 root; keep at least25GiB free for verified100M copies
plus lifecycle data. The commands below use ROOT as the existing g2suite root.
Use the psutil-equipped Python environment, and run from the repository root.

1. Reuse the immutable v9 source/build and scale-v2 actual100M inventories,
   with their original [replay and evidence](../g2suite/REPLAY.md). Do not
   rebuild a baseline from subsequently changed native sources.
2. `python research/p03-gate/prepare.py --root ROOT --version pg0`
3. `python research/g2suite/build.py --root ROOT --version pg0 --source ROOT/p03-gate-source-pg0`
4. `python research/p03-gate/diagnose.py --root ROOT --host windows` (or `wsl`).
5. `python research/p03-gate/prepare_candidate.py --root ROOT`
6. `python research/g2suite/build.py --root ROOT --version pg1 --source ROOT/p03-gate-source-pg1`
7. Prepare qualification wrappers with `prepare_probe.py --root ROOT --parent v9 --version pgq0b`
   and `--parent pg1 --version pgq1a`; build each using build.py and its generated source.
8. `python research/p03-gate/qualify.py --root ROOT --host HOST`
9. `python research/g2suite/correctness.py --root ROOT --version pg1 --name correctness-pg1`
10. `python research/g2suite/p03_lifetime.py --root ROOT --version pg1`
11. `python research/p03-gate/compare.py --root ROOT --host HOST`
12. After both hosts finish, collect each with `collect.py --root ROOT --host HOST`
    and run `python research/p03-gate/audit.py` against the immutable archives.

Builds use the existing O3/fat-LTO/native-CPU profile, not debug or profiler
binaries. WSL build commands require the established RUSTUP_HOME/CARGO_HOME
and PATH under `/var/tmp/pbe-m0-20261205`; build receipts preserve exact flags.
Every output directory/archive is create-only. Preserve failed attempts and
choose a new run name rather than overwriting evidence.

The repository journal records outer commands; native commands.jsonl retains
each invocation, stdout, return code, OS peak memory, process I/O and timing.
Archives include source snapshots and hashes; actual databases and binaries
remain on SSD. The independent audit can run without those large artifacts.
Verification is of the explicitly warmed adapter profile, not a cold-device
promise or a full integrated256-bit CAS/AC qualification.
