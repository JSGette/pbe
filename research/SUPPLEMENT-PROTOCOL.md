# Supplemental protocol B, registered before supplemental runs

The initial P06 result is **10,000 sequential edits from seed 20261205**, not
10,000 independent seeds. The original protocol used the word seeds incorrectly;
its P01 map test also uses one seeded sequence of 1,000 edits. The raw P06 `seeds`
field is misleading and must be read as edit count. Original files are preserved.
This supplement adds independent coverage rather than relabeling the old sample.

On each host, in Windows→WSL order after the base campaign:

1. Kill a real child process after record insertion, edge insertion, binding
   insertion before commit, and after commit. Reopen SQLite WAL/FULL and require
   `(record,edge,binding)` to be `(0,0,0)` before commit or `(1,1,1)` afterward.
   This is process-failure evidence, not power-loss evidence.
2. 10,000 independent seeds, reset model state per seed, 10 mutations per seed;
   compare reuse with cold recomputation after every mutation. Randomize release
   ordering of one parent and six borrowed leases per seed.
3. Grow the exact-lookup fixture to 1,000,000 dependency nodes and 1,000,000
   unrelated records. Five fresh processes; SQL authorizer, builtins.open plus
   io.open/os.open/os.stat/os.lstat traps. Measure database open separately.
   Run GC while a root lease is live; require all 1M unrelated records collected
   and live dependency retained. No numerical promotion threshold is changed.

The original 100M-unrelated-record gate, 10k concurrent GC races and full typed
evaluator remain untested. No result from this supplement may imply those passes.

## Amendment C: indexed inbound references

The first Windows supplemental process was stopped after 217.15 s total wall
time, during GC. A read-only observer saw 2,000,001 records, zero bindings and
one live lease. EXPLAIN confirmed `SCAN edges` when checking references to each
deleted record: `edges.child` lacked an index. This is a real scaling defect.
The interrupted attempt and query plans remain in the journal; no timing from
that partial run is treated as completed. Its scratch database is retained.

Add indices for all inbound references (`edges.child`, `bindings.value`,
`pins.value`), rerun correctness, then fresh Windows `windows-supplement-v2`
and fresh WSL `wsl-supplement` scratch trees with the same sizes and procedure.
Phase results are additionally fsynced to JSONL after each completed phase so
future interrupted attempts do not lose their preceding results. A process
crash leaves a durable lease without owner recovery; this known capability gap
blocks production qualification and is not papered over by automatic deletion.
