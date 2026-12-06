# Namespace layout and latency attribution replay

Use a fresh SSD root, Python 3.11+ with psutil, Rust 1.94.0 and the pinned
offline dependencies/toolchain from build receipts. Windows used E: NTFS;
WSL used ext4 in an E:-backed VHDX, on the same host. Run host campaigns
serially. Large data must remain outside C:. No device-cold claim is made.

Extract the archived build-n5/source first and build it with
`research/g2suite/build.py --root ROOT --version n5 --source SOURCE`.
For each version n6a, n7a, n8b, run these commands to completion:

```text
python research/namespace-layout/prepare.py --root ROOT --version VERSION
python research/g2suite/build.py --root ROOT --version VERSION --source ROOT/namespace-layout-source-VERSION
python research/namespace-layout/qualify.py --root ROOT --version VERSION --host HOST --name namespace-layout-HOST-VERSION-qualification-v2
```

Alternatively build the exact archived final source trees. Source/build and
campaign directories are create-only. Preserve failed receipts. build.py now
refreshes copied mtimes before invoking Cargo: copy2 plus a shared target once
reused n7a as n8a; the independent format oracle rejected it. n8b is the same
source content rebuilt correctly. Final build hashes must differ by variant.

Build profile: opt-level3, fat LTO, one codegen unit, panic abort, incremental
off, target-cpu=native; native C uses /O2 /Ob3 /arch:AVX2 on Windows and
-O3 -march=native -mtune=native on Linux. Rebuild on a different CPU.
The immutable stores use SQLite WAL/FULL, 8MiB cache, 4GiB quota, and
128-record/1MiB pending bound. This is not a whole-process memory bound.

Then run, serially:

```text
python research/namespace-layout/benchmark.py --root ROOT --host HOST
python research/namespace-layout/format_probe.py --root ROOT --host HOST
python research/namespace-layout/summarize.py --root ROOT --host HOST
python research/namespace-layout/collect.py --root ROOT --host HOST
```

HOST is windows or wsl. The benchmark fully validates 27 format-specific
seeds, then measures 180 edits in five rotating-order blocks across three
layouts and 60 edits in 30 alternating n5/n6a tail pairs. Each measured edit
uses a fresh fsynced clone. Copying, independent hashing, scans, audits and
validation calls are outside the edit timer. Do not run builds, other native
campaigns, or heavy I/O alongside timed edits. All slow samples remain.

Every sample checks old/new point values and head generation. Every final
block layout tree (36 per host) gets a full independent entry/canonical/page
audit plus a native semantic scan; digests must match across formats, and
canonical IDs must match within each format. n5/n6a also require identical
edit results and algorithm counters. Expected error/crash exits2/86 remain
in receipts. Final qualification totals: n6a56/187 cases/calls; n7a and n8b
59/196 each, per host. Rejected qualification attempts are archived separately.

After both hosts:

```text
python research/namespace-layout/audit.py
python research/namespace-layout/write_report.py
python research/namespace-layout/update_docs.py
```

audit.py works offline against shipped archives and verifies archive, source,
harness and raw receipt hashes/bindings, aggregates, qualification receipts,
cross-host canonical roots and cross-format semantic digests. Physical CAS
packs/SQLite/binaries stay on SSD; the archive carries source, build settings,
controls and receipts to reproduce them. Disk metrics are logical file lengths
and encoded bytes, not host-device writes, filesystem journal or VHDX allocation.

Layout p95 with five observations is the maximum; tail p95 uses nearest rank
over thirty observations. Trace scopes overlap (put_total includes its children,
index_apply includes commit, namespace_work includes intermediate flushes).
Do not sum inclusive scopes. A reproduced phase delay cannot retroactively
attribute the original uninstrumented spike. The 25ms gate is unchanged;
M0, production SourceFs, coherent live ingress and native Mac/ARM remain open.
