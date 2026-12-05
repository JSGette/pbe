# Page-cache amendment after the first real-graph failure

Both v1 studies passed 1k and failed at 5k with SQLITE_NOMEM under the registered
4MiB SQLite/4MiB record split. SQLite's default connection cache target remained
8MiB. Before failure, cache usage was 4,087,288 bytes on Windows and 4,104,648 on
WSL; hard-cap counters stayed below 4MiB and all Rust/root/SQLite current charges
returned to zero. This demonstrates enforcement but insufficient cache policy.

Before retry, register an explicit connection cache target of one quarter of
the SQLite partition (whole KiB; minimum 16KiB, SQLite's i32 setting limit).
Apply/read back after Store opens and before graph work. Keep the hard cap and
all registered total/record/SQLite partitions unchanged. Startup still occurs
under the hard limit and may fail cleanly. Do not rely on global soft-limit
reclamation or increase a declared partition to make a run pass.

Retain failed v1 receipts. Rebuild immutable v2 binaries; repeat unit/correctness
matrix and the original graph/error matrix. Performance pairs compare the final
policy with the legacy consumer. No claim that this fixed split is optimal.
