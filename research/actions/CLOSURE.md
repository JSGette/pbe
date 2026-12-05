# Ownership and closure: finite CAS-native actions

| Domain | Owner/lifetime | Qualification |
|---|---|---|
| Sealed plan/source/tool blobs | CAS plus SQLite plan entry | Byte integrity; original paths absent on resume; no directory snapshot semantics |
| Output artifact | CAS object published directly by leaf | fsync file, atomic link; no output tree; no host-power-loss proof |
| Local AC | SQLite WAL/FULL transaction | Semantic definition/hash + output digest; committed only after wait/verification |
| Attempts | One coordinator, generation fence | Running before spawn, abandoned on restart, complete with AC transaction |
| Child lifetime | Existing OS containment + shared generation lease | Trusted direct leaves only; parent kill independently observed |
| Ready DAG | Finite in-memory plan | <=256 nodes; not disk-primary general scheduler; no total memory qualification |
| CAS retention | Retained for campaign | Automatic GC, root leases for tree/object eviction and AC repair remain open |
| Source filesystem API | Planned CAS Merkle snapshot | Not implemented: glob/load/negative lookup, mutable-workspace coherence |

Incomplete/corrupt CAS/AC fails closed. Success never silently refers to a missing
object. Future GC-aware miss/recompute must retain the original sealed context,
not reread a mutated workspace. Historical filegroup export paths are experiment
fixtures, not the current product storage architecture.
