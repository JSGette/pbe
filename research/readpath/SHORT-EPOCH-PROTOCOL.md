# Stage C: release SQLite snapshot after exact acquisition

Declared after Stage B retention showed 34,204,272 WAL bytes under a held
reader and 32MiB of writes (both hosts). Keep that result and rp2 sources.

New mode `epoch-short`: retain the same shared GC gate for the whole consumer
lifetime, but commit the read-only SQLite transaction immediately after exact
binding/admission and root integrity checks. Root bytes/ID are already captured;
future child reads use immutable RecordIds, and coordinated GC cannot delete or
relocate their data while the shared gate remains held. No lease or publication
durability setting is weakened; durable producer commits remain unchanged.
Revocation after admission still permits the held consumer to finish.

Compare all three modes (`durable`, `epoch`, `epoch-short`) on the same fixtures
and binary. Repeat the complete lifetime/negative/race proof, model and Stage B
scale/guest-cold/retention matrix for rp3. The only intended difference from the
long epoch is SQLite snapshot lifetime. Keep first-call and warmed samples,
retain every block, and run timing hosts serially.

Success means no false hit or reclaimed dependency, unchanged canonical results,
and WAL can checkpoint under held reader. Global GC remains deferred: this does
not solve writer quota, bounded consumer lifetime, per-root/per-segment epochs,
uncoordinated legacy processes, aliases of cache paths, or remote leases. No
production promotion or whole-G2 pass from this experiment.
