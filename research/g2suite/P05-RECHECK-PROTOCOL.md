# P05 complete scale rerun after cross-host envelope audit

2026-12-05, frozen before rerun. Use the same immutable v4 binaries, prior
10000-seed correctness proof and all 117 operations/configurations from
P05-SCALE-PROTOCOL.md. Only output directory changes to p05-scale-v4-recheck.
Fresh graph inventory grows through1M/10M/100M; no reused/smaller substitute.

Reason: original Windows wrapper ended20:37:07.858801 while the WSL wrapper
had started20:37:05.076089. Native journals show Windows child ending
20:37:07.812789 and WSL child starting20:37:08.453931, but backward guest UTC
steps elsewhere make that insufficient as a strict common-clock proof.
Original 234 rows remain immutable and are secondary, unqualified for the
cross-host serialization assertion. This is a protocol audit correction,
not selection by favorable latency. Use every new row as the primary series.

Wait for the entire Windows wrapper to finish before launching WSL. No builds,
copies, archive generation or large hashing while either timed script runs.
Validate per-journal causal start/finish and Windows-host wrapper envelopes;
retain guest UTC backsteps without changing raw timestamps or monotonic durations.
