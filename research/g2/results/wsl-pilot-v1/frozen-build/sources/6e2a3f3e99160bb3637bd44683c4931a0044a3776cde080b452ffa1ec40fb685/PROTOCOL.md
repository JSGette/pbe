# Preregistered supervisor-death containment and generation fencing

Date: 2026-12-05; parent d38184b3175db541d3691de38699fa27e9ce69807f1960c882b257d1739997f9.

Add opt-in `--recover-state DIR` to the finite trusted supervisor. Before any
spawn, Windows joins the supervisor itself to a private, noninheritable
KILL_ON_JOB_CLOSE Job Object, so child membership is inherited atomically. Only
after every child is reaped may normal shutdown disarm/close that job. On Linux,
pre_exec installs PR_SET_PDEATHSIG(SIGKILL) and rechecks the expected parent PID.
Only trusted direct leaf workers are qualified, with no credential transitions.

An exclusive coordinator file lock rejects concurrent supervisors using the same
state directory. A separate generation file is held shared by each worker before
record/SQLite admission and until its run finishes. A new coordinator must acquire
that file exclusively, advance a checked generation counter, sync it, then hold
it shared for the run. Workers verify the passed generation under their own shared
lock. This fences restart against prior memory owners and rejects delayed stale
workers; PID tables are not the authority. Malformed/torn generation metadata
fails closed. Host/power failure durability and metadata repair are not qualified.

Recovery is caller-driven full replay into new output paths. Preserve old partial
outputs, do GC, verify zero durable leases and every replay output against the
existing actual Bazel oracle. Do not claim automatic persistent queue checkpoints,
exactly-once actions, generic descendant containment or RSS admission.

Validation on Windows and WSL (1k graph, four jobs, R=2/S=2MiB, aggregate 8MiB):

- Rebuild normal supervisor/worker with existing O3/LTO/native flags; unit suites.
  Separate `lifecycle-probe` builds expose deterministic pause markers only for
  fault testing. No probe in timing. Existing lifecycle matrix is replayed with
  the new normal pair and recovery enabled.
- Positive control: kill the old unprotected supervisor after two workers start;
  observe a live orphan, then explicitly clean up owned children. A control that
  cannot demonstrate the gap is reported inconclusive, never silently passed.
- Kill the protected supervisor at probe parent-before-spawn, parent-after-spawn,
  worker-before-generation-join and worker-after-generation-join. Also kill a
  normal supervisor during real file delivery, three repetitions. Observe all
  captured direct children as terminated/nonrunning (Linux zombie is not reaped),
  with no harness child kill on the protected success path. Restart the same
  state with fresh output paths, GC/replay and oracle parity each time.
- Reject a second live coordinator; reject stale generation, incomplete generation
  flags and malformed generation content before Store/domain admission. Hold an
  independently opened shared generation lease and demonstrate that a new parent
  admits no worker until it is released. Record both observation and release.
- Normal cost: five alternating legacy/protected pairs, four jobs per batch at
  aggregate=8MiB (10 batches/40 workers per host), Windows then WSL serially after
  correctness. Keep all data, file validation outside elapsed interval; report
  wall/range and no unmeasured CPU or RSS claims.

Preserve failures, sources/binaries/protocol hashes, process identities, raw
events and independent output rereads. Publish report/RFC/replay to the existing
authorized PoC branch. M0 remains incomplete; action graph, general persistent
scheduler, native scale and deferred Mac/ARM are not closed by this increment.
