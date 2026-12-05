# Compiler-profile comparison — registered before measurement

User requested O3/compiler optimization during the accounting campaign. Existing
release already uses opt-level3. New perf enables fatLTO/oneCGU/nativeCPU and the
other explicitly recorded build options. Both builds must pass the same35
black-box groups on each OS. Compare the **bounded consumer with itself** across
builds, to separate compiler-profile observations from the bounded-vs-existing
consumer design comparison.

10 pairs per OS, alternating release/perf order, same sealed1,000-file workload,
same 8MiB domain/128KiB resident target, same output semantics and oracle. Fresh
process/output directory every sample; source workspace quarantined. No parallel
builds/performance jobs. Windows thenWSL. Record both binary/check-receipt hashes
and require native .rs source identity between the successful builds. Cargo
profile/source snapshot differences are explicit. Include full process wall,
CPU/high-water memory/observer cost. No OS cache flush; report descriptive ratios,
not an exhaustive search/global-best claim. PGO/cross-language LTO are not run.
