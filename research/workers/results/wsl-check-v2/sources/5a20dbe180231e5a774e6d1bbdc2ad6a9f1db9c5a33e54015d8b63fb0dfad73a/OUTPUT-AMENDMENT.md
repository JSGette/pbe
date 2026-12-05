# First integration failure: output ownership

Both v1 checks failed on the first real consumer before artifact delivery. The
supervisor created the output directory before spawn, but the existing consumer
already owns the atomic fresh-directory creation. It correctly rejected the
preexisting directory (Windows error 183, Linux error 17). Both processes were
reaped before their 4MiB permits were released; parent and child counters reached
zero. This is an integration bug, not a memory-capacity failure.

Before rerun, remove the supervisor's duplicate directory creation. Preserve its
preflight fresh/unique-path validation and leave the atomic claim to the trusted
consumer. Keep worker binary, capacity matrix, timeouts, work and acceptance
unchanged. Retain the v1 source/binary and both failed receipts; rebuild supervisor
and rerun the entire correctness campaign in fresh v2 paths. Timing starts only
after corrected correctness passes.
