# One-root read session: preregistered M0 experiment

Recorded before implementation measurements on 2026-12-05. Previous
[lease-cost diagnosis](../lease-cost/REPORT.md) found durable publication to
dominate WSL acquisition. This experiment reuses the unchanged Store and its
lease/GC/recovery protocol; no schema, durability or original acquire change.

Candidate: a scoped session owns one existing durable lease for one exact
context/label/root. First response uses Store::acquire unchanged. Subsequent
requests recheck admitted binding and equality with the pinned root, then read
and hash-verify the record again. No record-result cache, edge traversal or
SourceAPI access. Admission linearizes at the binding SELECT. A concurrent
revocation after that SELECT may allow the already admitted read to complete;
the next read must fail. A different rebound root requires a new session.
Explicit close releases the lease; Drop tries release, and process death leaves
the existing lock-file recovery mechanism responsible. No lock is released
before the last admitted get finishes. SQLite remains WAL/FULL, mmap=0, 8 MiB.

Bound: one pinned root, 1..1024 requests per session including the first; no
growth with inventory and no retained decoded result cache. This is a count
bound, not an idle timeout or a bound on the root's transitive closure. The
existing lease can pin its reachable closure until close/death. Large-value
memory admission, multiple roots, eviction/TTL, arbitrary API compatibility,
host-power-loss safety and evaluator scheduling are outside this PoC.

## Correctness before timing

Use small deterministic fixtures, with independent identity oracles. Validate
ordinary reads/explicit close/Drop, request-cap rejection, missing/revoked
admission, conflicting rebind, corrupted-record rejection and cleanup on error.
Use separate processes and barriers to unbind+GC after a repeated request's
admission SELECT but before get: the admitted get must succeed, retain the old
root/child while the lease is alive, and the next request must fail. Test two
owners, kill one, recover without collecting the surviving owner's closure,
then close the last owner and collect. Kill after lock-file creation and after
committed admission, exercise GC while reads run, and verify SQLite integrity,
FKs, leases and orphan files after cleanup. Keep all raw command/IPC receipts.

## Performance and observation

Windows x86_64 NTFS on E: and WSL2 x86_64 ext4 in the E:-hosted VHDX, serial
timing. O3/fat LTO/one codegen unit/native CPU with the same C optimization
flags as the preceding study. New compiler outputs, binaries and databases
stay on E:/ext4. No copying/building/hash scans during timed arms.

Use copies of G2 small (2004 records, depth 1000) and large (101000004 records,
depth 1M) fixtures. Same binary has baseline acquire/release per request and
candidate session per batch. For each host/fixture, five blocks alternating
variant order, batch sizes 1, 10, 100, 1000. This is 160 timed processes and
44440 successful request responses. Fresh Store/process per batch; cache is
not forcibly cold. Do not compare the two fixture points as isolated size or
depth interventions. Keep original input databases untouched.

Report first response separately from subsequent responses; per-request native
lookup component; all lease-release calls; full batch wall time including
release and common result checks; total process native/open/close and OS/SQLite
memory/CPU. Store opening and process launch are excluded from first-response
API time and must remain visible separately. Sequential samples and five blocks
on one host are not independent-host replications. No subtraction of overhead.
Candidate's 1000 repeated reads are not 1000 independently acquired pins.

Acceptance for this experiment: raw correctness/identity/census assertions and
complete paired measurements, whether speedup is positive or negative. Baseline
must make N acquire + N release calls; session one acquire + N-1 checked reads
+ one release. Read SQL authorizer must deny writes/edges; count each record
get. Publish first-response latency even if it still misses 1 ms. Stop once
these finite claims are tested and documented. A fast repeated read cannot
promote the original standalone P04 latency gate, G2, or M0.
