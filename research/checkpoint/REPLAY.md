# Bounded WAL checkpoint replay

Use a fresh SSD root, Python 3.11+ with psutil, Rust 1.94.0 and the pinned
offline dependencies/toolchain from build receipts. Windows used E: NTFS;
WSL used ext4 in an E:-backed VHDX on the same host. Run hosts serially.
Large data stays outside C:. These are fresh process/clone tests with warm
host caches, not device-cold measurements.

Extract `build-n6a/source` from an evidence archive into a separate source
directory. Build with `research/g2suite/build.py --root ROOT --version n6a
--source SOURCE`. For each cp0, cp1 and cp2, run to completion:

```text
python research/checkpoint/prepare.py --root ROOT --version VERSION
python research/g2suite/build.py --root ROOT --version VERSION --source ROOT/checkpoint-source-VERSION
python research/checkpoint/qualify.py --root ROOT --version VERSION --host HOST --name checkpoint-HOST-VERSION-qualification
```

Alternatively build exact archived candidate source trees. Source/build and
campaign directories are create-only. Preserve failures, including incomplete
build directories. Build scripts refresh copied source mtimes before Cargo.
In WSL export RUSTUP_HOME, CARGO_HOME and PATH to the installed Rust toolchain;
the recorded installation uses `/var/tmp/pbe-m0-20261205/{rustup,cargo}`.

Profile: O3, fat LTO, one codegen unit, panic abort, incremental off,
target-cpu=native; C uses /O2 /Ob3 /arch:AVX2 on Windows and
-O3 -march=native -mtune=native on Linux. Rebuild on a different CPU.
SQLite WAL/FULL, cache_spill OFF, auto-checkpoint OFF, cache 8 MiB,
128-record/1 MiB pending bound and original CAS format remain unchanged.
Runtime checks require default local unix/win32 VFS and sectors 512..65536.

The recorded campaign reused five immutable n6a seeds from the previous
namespace-layout campaign, validating source and copy hashes. For a fresh
replay, create equivalent seeds without running the earlier format study:

```text
python research/checkpoint/replay_seeds.py --root ROOT --host HOST
python research/checkpoint/benchmark.py --root ROOT --host HOST
python research/checkpoint/summarize.py --root ROOT --host HOST
python research/checkpoint/collect.py --root ROOT --host HOST
```

Use HOST=windows or wsl. If reusing existing seeds, omit replay_seeds.py.
The benchmark runs 165 layout samples in five rotating blocks, 90 tail
samples in thirty rotating triples, and ten n6a/cp0 instrumentation controls.
Every timed edit starts from a fresh fsynced clone. Cloning, validation calls
and full audits are outside the timer. No builds or heavy I/O alongside
timings. Keep all slow observations. Point values, old snapshots, head
generation, exact new roots and algorithm counters are checked each time.
Five full seed audits and nine final full tree audits run per host.

Qualification includes 56 cases per candidate/host: inherited namespace
regressions, runtime facts at four quotas, pinned SQL reader backpressure,
idle connection WAL retention, forced checkpoint crashes, active-WAL crashes,
and the 4065 integer-MiB quota equations. Logical file lengths are bounded;
physical device allocation, filesystem journal and VHDX sizes are separate.

After both hosts:

```text
python research/checkpoint/audit.py
python research/checkpoint/write_report.py
python research/checkpoint/update_docs.py
```

The offline verifier checks shipped archive/source/harness hashes, native
command pairing, exact sample bindings, all aggregates, qualification event
envelopes, cross-host source bytes and canonical roots/counters. Packs, SQLite
stores and binaries remain on SSD; build source, flags, controls and receipts
are archived. Source hashes are platform independent; binary hashes are not.

The p95 of five samples is their maximum; tail p95 is nearest rank over thirty.
Trace intervals overlap: do not sum inclusive parent scopes with children.
Native timing includes store close; OS wall time also includes process launch.
Crash tests cover process termination, not loss of device power. The 25 ms
gate remains unchanged. M0/G1/G2 and native Mac/ARM remain open.
