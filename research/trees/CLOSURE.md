# Source snapshot closure ledger

| Domain | Representation and ownership | Qualified boundary |
|---|---|---|
| Source file | Immutable CAS byte blob | SHA-256 plus executable boolean in parent entry; no inode/ACL contract |
| Directory | Canonical sorted JSON CAS node | Exact portable names, entry kind/digest/execute bit, empty directories |
| Source snapshot | CAS descriptor + WAL/FULL registered root | Protocol/profile/tree/exclusion closure; candidate alone is not published |
| Read/list/glob/absence | Root-bound view and directory witnesses | No live-workspace fallback; bounded finite API, no Starlark integration |
| Action context v2 | Root plus sealed plan/tool/known source binding | Source-free execution, semantic AC reuse, real Bazel byte oracle |
| Legacy action context v1 | Original encoding unchanged | New coordinator replays copied real v0.14 CAS without execution |
| Ingestion consistency | Two equal complete scans | Detects tested between-pass change; not atomic/hostile workspace snapshot |
| Lifetime | Existing coordinator/generation file locks | One command per CAS, direct action leaves retain prior containment |
| Retention | All experiment objects retained | Automatic tree GC/leases, eviction/repair and host-power loss remain open |
| Memory | Finite metadata/scan caps | No total RSS/hard ByteBudget qualification |

Windows real symlink creation was unavailable (WinError 1314); junction rejection
was exercised. WSL symlink rejection and POSIX execute-bit changes were exercised.
Do not treat platform capability absence as a pass. Output trees remain absent;
source snapshots and generated outputs use the same CAS representation.
