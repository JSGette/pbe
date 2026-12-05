# Observer-free timing supplement

Registered after the memory campaign, before supplemental timing. The memory
observer consumed a median 734ms CPU per Windows warm PBE request and 1266ms for
Bazel. Retain all original results and disclose that wall includes that load.

Repeat 10 alternating pairs per cold/warm scenario on each OS, with identical
binary hashes, source manifest, provider, per-file sync and correctness checks.
Use fresh cold databases/output bases/workspaces and a separate owned warm Bazel
server. Reuse the immutable prepared PBE warm store and installed Bazel tools.
Run Windows then WSL serially. No memory polling or background build/test load.
Wait for subprocesses using blocking wait; a sleeping deadline thread only wakes
to kill the owned process tree on timeout. Record stages, full request wall and
raw stdout/stderr. These are separate requests from the memory campaign; never
claim memory and supplemental timing are simultaneous samples.

Report observer-free timing as the primary wall comparison, original sampled RSS
as separate memory evidence, and both timing tables so overhead is reviewable.
Any difference also includes normal run-to-run conditions and removal of POSIX
wait polling, not a pure estimate of observer causal cost. Existing finite
filegroup scope, immutable-input distinction, n=10 descriptive statistics and
incomplete M0 limits continue to apply.
