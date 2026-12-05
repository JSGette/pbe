# P05 remaining graph shapes and scheduler diagnostic

Candidate v8, following v7 epoch proof. One SQLite actor, FULL durability,
1024-event quantum, native optimized build. This is not a parallel CPU pool.
First run small bipartite/diamonds and FIFO/reserved probes against independent
closed forms; rerun the previous 230-case native DAG/cancellation corpus.

Five blocks per host, hosts serialized: isolated ten const(17) requests;
ten requests injected at event 100000 into a million-node chain, and at
event 2000100 into a million-parent hot-child graph. Compare FIFO and a
work-conserving one-in-eight event service reservation for the small-job class.
Record each completion only after its quantum commits. Retain all ten values,
latencies, total background throughput, RSS, and database evidence.
Report p95 per ten-job batch and ratios to isolated p95 times eight. Five
blocks cannot establish a production tail distribution. Event reservation
is not an equal CPU-time reservation: heterogeneous step costs and transaction
commit latency remain visible and require scheduler design review.

Run a 10000 by 1000 complete bipartite dependency graph (10M inner edges plus
10000 root edges), with independently checked result 5005000000 and exactly
11001 producer executions. Also run 100000 independent diamonds sharing one
leaf inside each diamond, result 500000 and exactly 400001 producers.
These are real dependency requests; already finished shared children need
no retained wait row. This is not a claim that 10M simultaneous waits were held.

Failures are evidence; no tuning or percentile selection after measurements.
