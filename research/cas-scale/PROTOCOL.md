# Mandatory b4 -> CAS256 scale bridge

Parent b9a6ebd, immutable build-b4. Reuse CAS codec/IDs, FULL SQLite+packs,
local AC, epoch-fenced evaluator, native heap cap and RAII budget. No namespace
tuning, new allocator, production frontend or numerical gate relaxation.

Required observable results on Windows and WSL (native ARM/Mac owner-deferred):

- Bounded transactions for evaluator seed/cleanup and logical GC. Complete
  actual1M chain, fanout and shared fanin/hot graphs with exact result/execution
  oracles, RAM512MiB; failure/cancel/crash must permit clean retry.
- Same shared CAS256 catalog grows to actual1M,10M,100M unrelated canonical
  records. At each size, three serial blocks, demand1k/10k and1/64 requesters,
  actual misses and exact hits. Native+Rust+OS accounting; <=512MiB and <=10%
  maximum RSS growth1M->100M for matching fixed-demand arms. Report failures.
- Exact-hit authorizer only CAS records/bindings, no source or evaluator work.
  Full uniform reads validate locator checksum, canonical type/identity and
  expected payload, not index-only lookup.100k reads, three warmed blocks per
  size; all warmups retained. Report throughput against original100k/s P03
  reference, without calling it a full P03 cold/lifecycle qualification.
- Regression proof reuses unchanged b4 evidence by source mapping; rerun c3
  composition and targeted new transaction/crash/boundary checks on new binary.
  Exercise real referenced closure and GC/relocation, including large sweep;
  independently verify bounded samples, SQL counts/integrity and canonical IDs.

Fixture preparation is outside latency measurements: external sort of genuine
SHA256 IDs for numeric unrelated leaves, then bounded pack-before-index commits.
One global sorted corpus is shared between host fixture builders, with immutable
hashes. Growing prefixes have different key-range coverage; at100M the full
corpus is present. This is a valid fixed-demand inventory-growth experiment,
not a randomized-write benchmark or a claim that arbitrary ingest is sorted.
Seed watermark shares the atomic index batch with pack locations; crash/reopen
must never advance it past durable data. Never retain all100M keys in RAM.

RAM and disk quota are separate. Scale disk policy permits256GiB logical Q to
allow a16GiB metadata arena; that quota is not physical preallocation or a claim
of free capacity. Check actual disk growth at each scale, with >=5GiB free
headroom before the next stage. Windows E: initially115.8GB free; WSL ext4
26.3GB free. Corpus/run scratch stays on E: and is shared, so WSL need not store
another8GB sort corpus. Retain all fixtures/failures; no deletion to make room.

All builds O3/fat LTO/one codegen/native CPU. Timed campaigns serial across
hosts and exclusive of fixture generation. All operations and raw receipts
logged. Stop after this bridge and an honest RFC/ADR/closure update; this alone
does not close G1/G4/G5/G6/G0 or prove a universal per-object ByteBudget.

Large GC uses a separate1M unrelated +1M referenced-chain fixture, preserving
the actual100M inventory for later work. This proves million-node closure and
million-record sweep, not100M GC latency. No extra full100M clone is needed in
the space-constrained WSL filesystem. Actual100M full reads and evaluator
inventory-growth qualification remain mandatory and unchanged.
