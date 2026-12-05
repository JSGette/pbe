# Parent-death and generation ownership ledger

Protection is opt-in via `pbe-workers --recover-state DIR`. The state is a trusted
local directory on NTFS or WSL ext4. An exclusive OS lock on `coordinator.lock`
rejects another live coordinator. A second file, `generation`, is the independent
memory-owner fence: the parent must exclusively acquire it before advancing its
checked counter, syncing it and retaining a shared lock. Each worker independently
opens/holds a shared lock and checks its expected counter before any record/SQLite
domain admission. The worker keeps that file alive until its run returns.

If the parent dies, a new coordinator cannot pass the exclusive fence while any
old worker retains its shared lease. A delayed old worker either joins before
the fence (which waits for it) or sees the newer counter and rejects admission.
Thus a recycled PID or completion message cannot authorize cross-generation
capacity reuse. A failed/torn/corrupt counter is rejected; no automatic repair is
attempted. The state directory must not be deleted or replaced while in use.

On Windows, before spawning, the standalone supervisor joins an unnamed Job
Object configured with KILL_ON_JOB_CLOSE. Its sole handle is noninheritable; child
membership is inherited from the parent, avoiding a post-spawn assignment gap.
Only after all trusted direct children are reaped does normal shutdown clear the
kill flag and close the handle. Error/abort paths retain the handle until process
exit, when the OS closes it. This is a one-run CLI lifetime, not a reusable library
manager. The behavior relies on [Windows Job Object semantics](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).

On Linux, pre_exec installs SIGKILL as parent-death signal and then rechecks the
expected parent PID. The callback only performs syscalls; it does not allocate or
lock after fork. The supervisor's spawning thread remains alive for the run.
Trusted workers do not change credentials or execute privileged binaries. Those
conditions matter because the signal has thread/exec caveats documented in
[PR_SET_PDEATHSIG](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html).
Only direct leaf workers are qualified, not arbitrary descendant trees.

Diagnostic pause markers are compiled only with `lifecycle-probe`; normal builds
ignore those environment variables. Four deterministic windows and three normal
delivery kills per host qualify the observed boundary. Old unprotected binaries
serve as a positive orphan control; the harness explicitly cleans up that control.
Protected successful tests never kill children from the harness. They distinguish
a Linux zombie (terminated/nonrunning, not reaped by the dead parent) from a live
process. Millisecond observations include polling and are not kill deadlines.

The new generation restores admission authority, not persisted task progress.
Recovery is caller-driven full queue replay into fresh output directories after
GC. Old partial files remain untouched. Replays verify the existing actual Bazel
provider and every output byte. The original source store is not rewritten.
Automatic checkpoint resume, exactly-once actions, host/power-loss recovery and
state repair remain unqualified. A 30-second fence acquisition timeout fails
closed if an old owner does not disappear; child joining itself may wait on the
trusted file lock and remains covered by the supervisor's worker timeout.

The ByteBudget remains reserved record/SQLite capacity, not RSS. State, locks,
parent/control/runtime/stack/allocator/OS costs stay outside that domain. No
host-wide pool, general action scheduler or broader source closure is claimed.
M0/G0-G6 and the owner's deferred Mac/ARM requirements remain open.

The first WSL build triggered a rustc 1.94 internal panic in dead-code diagnostic
rendering. Its raw backtrace and source snapshot are retained. The final module
allows intentionally unused halves shared by the two binaries; O3/LTO/native
flags and tests were preserved. Fresh v2 builds on both hosts passed.
