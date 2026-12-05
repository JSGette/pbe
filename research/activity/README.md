# Action journal

`actions.jsonl` is the append-only campaign journal. Each command has a started
and finished record linked by ID, exact argv/cwd, UTC time, exit code, timeout,
wall duration and SHA-256 of retained stdout/stderr in `logs/`.

File edits, source inspections, tool/API calls, methodological decisions and
publications are recorded as notes with relevant paths and hashes. The logging
operation itself is not recursively logged. Do not log credentials or unrelated
private output. A failed/interrupted command remains evidence, not a row to delete.

The owner requested per-action logging after RFC commit `2fe61b8`. Earlier actions
are explicitly retrospective: their record creation time is known, their original
execution time is not asserted. This is a research log, not an OS-wide audit trail.
Commands on WSL may be launched by the Windows logger so capture is on one timeline.

Some workers also append from WSL. Its UTC clock has measurable skew from Windows;
the append order, command IDs and monotonic wall durations are authoritative.
Never derive latency by subtracting timestamps from different clock domains.
The publication receipt records the final evidence commit and push. A final audit
commit may refer to a preceding push; a commit cannot contain its own resulting SHA.
