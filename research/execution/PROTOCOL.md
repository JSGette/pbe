# Shared CAS source capture and real action composition

Parent: composition c3 / commit1b942a5. Freeze before implementation/timing.
Windows x86_64 + WSL x86_64, native O3/fat-LTO/native CPU, all heavy data on E:.
Reuse c3 canonical packs/quota/reader/GC and q4 recovery; keep old evidence intact.
Reuse portable ASCII name/reparse/execute-bit validation from source_tree.rs,
finite Plan validation/action hash semantics from actions.rs/pbe-action-tool.rs,
and the proven Windows Job / Linux parent-death containment from lifetime.rs.

One SQLite catalog owns CAS, default local AC and bounded attempt metadata.
Capture a directory into immutable blob/directory/snapshot records, compare a
second scan before publishing a snapshot binding. Exact names; no symlinks or
reparse points/special files/case-fold collisions. New finite profile: depth64,
64 children/directory,4096 entries,64KiB/file,64 record refs. CAS and workspace
must be disjoint. Limits follow the existing record envelope; no watcher,
atomic/ABA-proof snapshot, general VFS, or full G1 qualification is claimed.

Seal a finite plan read from the snapshot. Context pins snapshot plus a record
of the executor binary digest. The trusted built-in action is launched as a
real child process of that same verified runtime (not an arbitrary compiler).
The runtime binary is the bootstrap executable, not an output-tree projection.
Its hash is in action identity. Input bytes go from CAS through bounded stdin;
the 65-byte deterministic output goes through stdout directly to canonical CAS,
without artifact files outside CAS or a second loose-object cache. Every action
key includes runtime, flavor and ordered CAS inputs. Child output is independently
checked before action-result/binding/attempt completion commit. Execution is
at-least-once; no external effect or exactly-once claim.

Finite coordinator: <=64 nodes,<=16 roots,<=32 inputs+dependencies/action,
<=1MiB total input/action,1..8 children. Reuse earlier ready/reap/deduplicate
logic; all dependency inputs must be committed before dispatch. Store attempt
states in the same quota arena. This action coordinator composes with the CAS
used by the numeric evaluator; it does not prove a general unified phase-free
interpreter or discovery/execution overlap. Pure evaluator remains available.

Exact context hit reads only binding/target under SQL authorizer, no source
capture, plan traversal, runtime hashing or scheduler entry. A fresh consumer
then explicitly reads selected root artifacts. Default AC also reuses unchanged
actions across different contexts. A held reader protects real old pack bytes
through unbind/relocation/GC. All mutators use existing writer admission.

Before serial timing, qualify on each host:

- Independent Python reconstruction of snapshot/context/action/output identities;
  sealed build and fresh output reads after workspace removal.
- Empty/nested dirs, path/name/collision/symlink restrictions and platform execute
  capability; detected edit between scans; explicitly disclose unproven ABA.
- Edit one input, add/delete/rename files, old snapshot preservation and AC reuse;
  ordered inputs, flavor/runtime-key invalidation and unreachable nodes.
- Jobs1/4/8, causal start/reap/commit receipts, shared-key deduplication,1/64
  subscribers and cancel-one/all; deterministic action failure and timeout.
- Kill supervisor with real children alive; all contained leaves terminate;
  retry reuses committed results and never exposes a partial target.
- Fault after child output / before atomic action commit / after action commit /
  before target commit; immutable AC integrity errors fail closed.
- Reader/GC, shared quota failure and retry; c3 regression proof on new binary.

Benchmark5 serial blocks/host (hosts not concurrent):17-action DAG, jobs1/4/8
cold semantic cache, one-file edit (2 actions), changed unobserved file (0 actions),
and100 fresh-process exact reads. Source capture scale16/256/1024 files is measured
separately. Report native/process/lookup time, parent OS peak RSS and separately
sampled descendant aggregate RSS; sampling is not a hard memory bound. No device
cold, Bazel ratio,24h soak, production stability or complete G1/G4/M0 claim.

Log every command/edit and preserve failed candidates. Audit archives/source
hashes/raw outcomes and publish full report/replay/RFC to the same PoC branch.
