# Namespace point lookup investigation

Parent b329ea9; Windows x86_64 and WSL Linux x86_64; SSD E: and
E:-backed ext4. Native Mac/ARM remains deferred. M0 remains open.

Observed counterexample: n11a flat-unique/10000 point lookup was slower
than n6a by 42% / 69%, reading 42671 / 1867 logical pack bytes.
Hypotheses: indirect-reference reads; entry reconstruction; canonical
re-encoding and hashing; process/store overhead. Diagnose before changing code.

Diagnostic stage: unchanged n6a, n11a and existing profiled n11p binaries;
five rotating blocks over flat-unique/10000, scale/10000,
ladder-shared/1024 and ladder-unique/1024. Exactly 60 samples per host.
Use hash-verified immutable seeds from namespace-format, fresh clone per call,
sync clone outside timing, verify returned value and unchanged inventory.
Keep all samples. Nested phase counters overlap; profiling is diagnostic only.
Run hosts serially. No device-cold or production latency claim.

Any candidate protocol is frozen after diagnosis and before candidate timing.
No change to integrity validation, CAS semantics, local AC or durable format
is justified by this diagnostic alone. Final report includes unsuccessful
attempts, evidence, replay commands and explicit acceptance decision.

## Candidate frozen before timing

Diagnostic shows canonical reconstruction costs 0.349 / 0.323 ms on the flat
unique counterexample (profiled Windows / WSL medians). n12a replaces only
namespace.rs decode: validates maximal front prefixes, names, flags, strict
ASCII-folded order and sorted fully-used reference tables in one pass.
It still reads every reference chunk and explicitly checks its identity.
Encoder, CAS/AC, format IDs, persistence, Store and compiler flags are unchanged.
Error wording/order can differ; acceptance and decoded values must agree.

Before timing: run inherited 85-case qualification and a native n11a/n12a
decoder differential probe on both hosts. Probe binaries n12q are excluded
from timing; byte-identical production decoder plus old reference decoder.

Performance: n6a/n11a/n12a, twenty rotating blocks, five shapes:
flat-unique/10000, scale/10000, scale/1000000, ladder-shared/1024,
ladder-unique/1024. Lookup plus single edit in each shape: 600 timings per
host, 1200 total. Reuse hash-verified seeds, fresh synced clone per sample,
include Store close, retain every observation, serial hosts. Check old/new
values, generation and unchanged lookup inventory; full independent and
native tree audits before timing and on the last edited result per group
and variant. n11a/n12a must have identical roots, counters and pack bytes.

Local adoption requires all correctness checks, flat-unique lookup median
at least 10% lower than n11a on both hosts, other median latencies no worse
than 10%, and maximum RSS no worse than 10%. n6a is a separately reported
reference; this targeted study cannot promote the global format or close M0.
No tuning/retries after measurements; a failed criterion is reported.

Probe correction before timing: initial Windows n12q stopped constructing a
positive Unicode fixture (PoC names are ASCII-only). Its binary and receipt are
retained. n12q2 changes only that fixture to valid ASCII mixed entry types;
Unicode remains a negative case. Production n12a decoder is unchanged.
