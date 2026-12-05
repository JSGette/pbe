# Preregistered finite executable DAG and durable result checkpoints

Date: 2026-12-05; parent 5379a2ec98e88fbdeecae145fa6d2bee3c042d2e180f43baa28aa9026ddc8666.

Add a native finite action coordinator plus a deterministic native leaf tool. The
same tool and dependency graph run through real Bazel 9.3.3 ctx.actions.run for
byte comparison. This qualifies a custom fixture action protocol, not arbitrary
Bazel rules, compilers, REAPI compatibility or phase-free discovery overlap.

Seal a <=1MiB manifest, <=256 nodes, ordered inputs/dependencies, selected roots,
explicit flavor environment and exact tool bytes into a dedicated SQLite/CAS
store. Resume by sealed context without original plan/workspace/tool files. Keys
include protocol, tool digest, normalized ordered input digests and explicit env.
Only reachable nodes execute. Validate unknown fields, identifiers, paths,
dependencies and cycles before dispatch. Ready work is bounded to 1..8 children.

Use the existing generation/OS parent-death mechanisms. SQLite WAL/FULL records
running attempts before spawn. Publish verified, fsynced output bytes to CAS
before atomically committing the immutable action result and attempt completion.
Restart abandons interrupted attempts only after the generation fence. Completed
verified results are reused; uncommitted actions may execute again. Execution is
at-least-once, with private attempt outputs and no exactly-once side-effect claim.
Keep corrupt state/output failures and orphan CAS/attempt files for diagnosis.

User amendment before the first build/measurement (2026-12-05): no output base,
bazel-out/bazel-bin analogue or automatically materialized output tree. CAS is
the sole artifact store; the leaf publishes directly through a CAS incoming file
and atomic object link. Local AC is enabled by default and stores semantic keys,
result digests and integrity records in WAL/FULL SQLite under CAS/control.
Only the CAS location is selectable in this prototype; configurable GC remains
unimplemented. Successful requests return CAS references, not exported files.
The original private-output/fresh-output-directory wording above/below is
superseded by this amendment. Input and tool bytes are read/executed directly from
CAS. Internal control logs/locks/SQLite are metadata, not build output artifacts.
Bazel alone still uses its conventional output paths as the independent oracle.
Add assertions for default CAS/AC, zero warm executions and no artifact copies.
An incomplete/corrupt AC closure must never become a successful cache hit; this
prototype reports an integrity error, with automatic repair/GC-aware misses open.
CAS-direct refinement before timing: after-output pauses inside the live leaf
after CAS publication but before its completion receipt/exit. Before-commit
pauses in the coordinator after reaping and verification. These now exercise
distinct process-lifetime boundaries; the preliminary adjacent parent hooks and
their passing runs remain historical evidence. Source directory Merkle snapshots
are the accepted design direction, not implemented by this finite flat manifest.

Tests on Windows and WSL:

- O3/fat LTO/one codegen unit/native CPU/panic abort normal pair, separate
  lifecycle-probe pair for deterministic crash points; existing lifetime tests.
- Actual Bazel oracle for a branched/diamond DAG; identical bytes for every node.
  Fresh-process warm run has zero executions after quarantining original inputs,
  manifest and tool. Restart uses only sealed records/CAS and a fresh output dir.
- Source edit, explicit-env edit, identical tool at a different path, changed tool
  bytes, coalesced identical actions and unrelated roots: verify key/cache effects
  and dependency ordering. Missing/corrupt CAS and tampered sealed definition must
  fail closed. Reject invalid/cyclic/path-escaping manifests before any spawn.
- Failed child and timeout never publish a successful result; dependent work must
  not run. Preserve already committed independent results for retry.
- Kill the probe coordinator at after-running, after-output, before-commit and
  after-commit. Restart the same context after source quarantine. The first three
  windows rerun uncommitted work; after-commit reuses its durable result. No false
  completion from an orphan file. Also kill a normal coordinator while a child is
  live and verify containment/fenced recovery. Record exact OS identities/events.
- Performance only after correctness: five cold/warm/edit cycles on a 64-action
  graph at jobs=2 per host; full source-sealing cost is included for cold/edit.
  Windows then WSL serially, no builds/checks overlapping timing. Record execution
  counts, monotonic wall/ranges and output hashes. No CPU/RSS/Bazel speed claim.

The coordinator retains a finite manifest and SQLite/control objects. Neither
those nor action runtime are integrated into the earlier record-domain hard
budget; do not claim a whole-engine memory bound. Scratch streaming is fixed-size,
but this is not a memory qualification. Host power loss, automatic CAS GC,
generic descendant processes, remote execution, arbitrary tools and a general
persistent scheduler remain open. No M0/G0-G6 promotion; Mac/ARM remain deferred.

Publish source/protocol snapshots, builds, raw action/Bazel/fault receipts, audit,
full report, replay and RFC amendment on the authorized PoC branch. Preserve all
failed attempts and measurement outliers.
