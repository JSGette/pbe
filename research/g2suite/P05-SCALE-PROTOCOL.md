# P05 v4 typed evaluator scale protocol

Frozen 2026-12-05 before scale timings. Prerequisite: 10,000 independent
randomized typed DAG oracle seeds plus 30 disk/RAM/cancel cases per host.
Candidate v4 includes the original Store P04 arm but this campaign executes
the separate typed evaluator in evaluator.rs. Windows and WSL run serially.

Inventory: grow the actual indexed nodes table to 1M/10M/100M. Definitions
0..9998 are map(next,+1), 9999 is const(1), unrelated nodes const(1). Fixed
demand 1k from root 9000 or 10k from root 0. No full-inventory startup scan.
Three blocks each with 1 and 64 shared root subscribers, at 512 MiB profile.
Engine RSS growth 1M->100M <=10% is computed per demand/subscriber condition;
preparation and OS cache remain separate. Attached inventory uses the same
SQLite connection; account attached-schema page-cache ownership in the audit.

Demanded scale: one 1M chain, 1M fanin, 1M fanout, 1M streaming sum and hot
child with 1M waiting parents at 512 MiB. Verify closed-form scalar/count
result and exact shared execution count. Scalar stream fingerprint is not a
materialized list. Cycle lengths 2 and 100k must error and drain waits.

Memory/request window sweep: 10k chain/fanin/hot with 64/128/256/512 MiB and
1/2/4/16/64 subscribers. RAM SQLite controls use identical bytecode/schema on
100k chain/fanin/hot when they fit; report total CPU/I/O and wall, including
prepare separately. This control is not an optimized HashMap scheduler.

Cancellation: original subscriber versus all subscribers on 100k chain/hot,
64 subscribers, cancellation at event 10000. Also 1M chain after 100k events.
Report complete detach-to-drain duration, not just marking a flag. Initial
1s p99 proposal is not inferred from a single sample; raw duration and failure
are retained. No cycles or waits may remain after terminal completion.

The v4 interpreter is serial (one CPU worker) and WAIT is a subscriber-count
barrier, not a wall-clock I/O simulator. It cannot qualify multiworker scaling,
real I/O delay, reserved-slice fairness, strict shared ByteBudget, disk-full
recovery or real concurrent generation races. Those cells remain explicit
work, never manufactured by relabeling parameters or counting oracle seeds.
The large sparse/deep/wide proof is useful independently of those cells.

No outliers dropped; performance failures do not abort the remaining matrix.
Correctness error aborts that candidate and preserves the partial corpus.
