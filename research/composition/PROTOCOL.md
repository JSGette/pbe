# G2 minimal CAS / evaluator composition

Freeze before implementation and timing. Reuse v9 pack/evaluator and q4 quota
contracts; old measured sources stay immutable. This is a research slice, not
full G2, G1/G4, a filesystem watcher, a production scheduler or a 24h soak.

One SQLite catalog owns 32-byte canonical CAS IDs, pack locators, ordered edges,
exact (ContextId,label) bindings, and original disk evaluator tables. Pack data
uses the original canonical identity function; context -> plan -> source bytes
are immutable records. Seal reads an input file once. Build on a miss reads CAS
records only; exact hit reads only binding and root, with an authorizer denying
source/edge/evaluator table access. Local AC is enabled by construction.

Reuse original evaluator state machine for chain/fanout/branch/failure/shared
requests and cancellation. A small bridge supplies sealed input, clears stale
pure attempt state and transfers the same SQLite connection. Checkpoint each
committed quantum. No external action or exactly-once effect claim. A crashed
pure attempt can be recomputed; no partial result binding may become visible.

Quota Q includes dynamic metadata reserve M=Q/4 (minimum Q32MiB), SQLite arena
M/4, normal packs (Q-M)/2 and maintenance packs Q-M. All live/stale evaluator
rows share that arena; all mutators share writer admission. Reuse committed-end
recovery and resumable relocation. This accounts logical owned-file lengths,
not filesystem allocation/volume space, and is not owner-complete ByteBudget.

CAS GC uses a bounded disk worklist and an exclusive reader gate. Keep roots
from both admitted and revoked bindings; preserve parent->child closure.
Unbinding may remove ownership but cannot invalidate already admitted readers.
Atomic publication validates child existence and immutable record/binding
collisions; publication/GC/relocation remain separate measured operations.

Acceptance Windows/WSL on SSD E:, O3/fat LTO/native CPU:

- Independent Python canonical IDs and values; same source/plan/context/root
  across hosts. Delete original source and build from CAS; exact hit must not
  enter evaluator or traverse edges. Wrong context/type/corrupt/missing record
  and revoked binding fail explicitly, without publishing an alternate result.
- Typed shapes, 1/64 subscribers, cancel one versus all; only live successful
  demand publishes a target. Pure attempt crash/restart does not expose a root.
- Two real readers, revoke/unbind, logical GC, relocation and physical GC;
  close/death releases ownership. Child edges protect retained closure.
- Publication faults before/after pack and index commit; relocation/resume
  faults; metadata FULL with no result binding; retry after stale attempt reset.
- Scale: 0/100k unrelated canonical records, 1k/10k demanded chain; Q32/128/512
  arena profiles, explicit resource failure where insufficient. This does not
  inherit prior 100M synthetic-key qualification.
- Five serial timing blocks per host, 20 fresh-process exact reads per fixture
  per block. Record open, lookup, native/process wall, RSS and file lengths;
  fresh process is cache-uncontrolled, no device-cold or build/Bazel ratio claim.

Retain every failed attempt, source snapshot and raw receipt. Audit independently,
publish full report/replay and RFC update. Stop this slice on these acceptance
conditions; keep uncovered G2 gates explicit rather than expanding into product.
