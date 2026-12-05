# P05 real asynchronous I/O, duplicate completion and atomic admission

Candidate v9; one durable SQLite metadata actor and 1/4/8/16 real native
worker threads. Pending and completed queues each hold at most 2W messages;
workers hold at most W jobs. Read an actual 32-byte file and validate bytes.
Optional cancellable delay and repeated SHA-256 CPU work run outside the DB
actor. A completed producer is deliberately notified twice; the second
notification must not execute it again. Generation and unresolved-state checks
apply to success and error messages. Epoch cancellation stops scoped workers.

Correctness: 10000 seeded native schedules per host, random io/hot-io DAGs,
1..7 leaves, 1/2/4/16/64 subscribers, 1/4/8/16 workers, quanta 1/7/128,
0/1ms delays; every 11th seed tests all-consumer cancellation at event 2.
Independent closed forms: io=sum(1), hot-io=sum(1+1), one shared I/O execution.
Also missing/corrupt I/O, original subscriber detach with survivors, 1MiB
atomic success and 128MiB atomic failure under a 64MiB profile. Oversize
must report ResourceExhausted before allocating the payload. This is a fixed
atomic reservation guard, not a proof of total allocator enforcement.

Performance, serialized by host: three blocks, workers 1/4/8/16,
profiles 64/128/256/512MiB, 256 leaves, 64 subscribers, 2ms delay and 1000
SHA-256 iterations per job. Include actual producer counts, worker concurrency,
RSS and all operation/open/process costs. Separate million-parent shared I/O
at 16 workers and 256MiB. Hash work is real but not a representative compiler.

This finite worker pool does not implement persisted in-flight I/O restart,
remote effects, general multi-epoch scheduling, or process-isolated workers.
These remain explicit integration requirements, not inferred passes.
