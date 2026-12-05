# Original Store P04 selective large-value and guest-cold arms

Candidate v4, original store.rs byte-identical to prior qualified reader.
Prerequisite p04-correctness-v4b: 10 cases per host, independent bytes/digest
oracle and identical cross-host root. Seed 64 x 1MiB chunks once; typed root
contains child IDs. Five fresh-process blocks request zero, one, three or all
64 chunks. Report root acquire/integrity/release, intentionally loaded bytes,
record count, wall/CPU/RSS separately. Exact root metadata must read one record;
selected payload adds exactly one record per selected chunk, no full closure walk.

For Linux guest-cold runs, checkpoint/close all writers, fsync DB, call
posix_fadvise(DONTNEED) for DB/WAL and verify all file pages nonresident with
mincore before each of five metadata-only or one-chunk requests. If verified
eviction is unavailable, mark the arm unqualified; never call fresh process
alone cold. WSL guest page eviction does not evict Windows host/VHD/device
caches and is not a native Linux cold-machine measurement. On Windows no
privileged global cache purge is attempted; OS-cold remains unqualified.

Runs are serial across hosts and other benchmarks. No timing outlier removal.
Original <=5ms cold / <=1ms warm proposals are retained for root acquisition;
large payload read service is reported separately and is not held to the small
root threshold. Publication/seed is measured separately; no claim to skip it.
