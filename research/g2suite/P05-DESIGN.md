# Disposable typed evaluator contract

Persistent SQLite tables own definitions, tickets, ready entries and wait edges.
One non-recursive interpreter executes bounded event quanta; every suspension
discards the loaded frame. Const/map/branch/join/concat_stream/fail/wait_io are
distinct instructions. Stream values use a count and deterministic scalar
fingerprint; they do not allocate a vector proportional to stream length.

Each dependency attaches a subscriber reference to a single ticket. Completion
drains waiters in bounded chunks; generation checks fence late delivery. Root
subscribers are separate from physical producers. Detaching the final reference
cancels a ticket and releases dependencies incrementally. Cancel of one root
must not cancel another live subscriber. Disk queues are the authoritative work
state; no Rust future/waker or recursive call per node is retained.

Cycles are detected at quiescence: no runnable event or external I/O remains
while demanded unresolved tickets exist. This is safe for the closed synthetic
language, where every nonterminal acyclic dependency eventually has a ready
leaf. It is not a production online cycle witness for arbitrary external effects.

RAM control uses the same interpreter and SQL schema in an in-memory SQLite
database. This isolates persistent state/I/O cost; it is not an optimally coded
HashMap evaluator. Additional naive resident-wait control demonstrates the
memory cost of retaining all edges. Report these limits explicitly.

Worker slots and concurrent requests must not be relabeled if a prototype has
only a serial interpreter. Fairness uses explicit request queues/reserved
event slices and wall measurements; synthetic clock ticks are not milliseconds.
Full matrix and unimplemented cells remain visible in the acceptance ledger.
