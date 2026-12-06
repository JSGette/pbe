import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
sums={h:json.loads((HERE/(h+'-summary.json')).read_text()) for h in ['windows','wsl']}
assert json.loads((HERE/'audit-result.json').read_text())['status']=='pass'
p=ROOT/'docs/architecture/RFC-001.md';s=p.read_text(encoding='utf-8');assert s.startswith('# RFC-001 v0.29:');s=s.replace('# RFC-001 v0.29:','# RFC-001 v0.30:',1).replace('Latest follow-up:','Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n'
s=s.replace(marker,marker+'\nLatest follow-up: [bounded namespace reference pages](../../research/namespace-refs/REPORT.md).\nSection 35 separates the eliminated deep radix chain from measured edit/read\ncosts and the unchanged 25 ms gate. No full G1/G2/M0 approval.\n',1)
s+='''
## 35. Namespace blob-reference pages (v0.30)

[Protocol](../../research/namespace-refs/PROTOCOL.md),
[full report](../../research/namespace-refs/REPORT.md),
[replay](../../research/namespace-refs/REPLAY.md),
[independent audit](../../research/namespace-refs/audit-result.json).
Completed 1020 edit/lookup/tail samples, 464 qualification case records and 132
full benchmark tree audits on Windows/WSL. Original n6a and compressed n8b
remain controls. All builds use O3/fat LTO/native CPU and SSD E: (WSL ext4
in an E:-backed VHDX). Native Mac/ARM remains owner-deferred. The previous
checkpoint experiment's retain decision remains: checkpoint before publish,
WAL/FULL, pack sync and Store close are included, not relaxed for timing.

New n9a separates leaf packing from direct blob-reference cardinality.
Leaves with <=64 distinct blobs use direct references. Larger leaves use
tag 2, u16 entry/blob counts and u16 blob slots, with 65535 for no blob.
Paths remain maximally front coded. Globally sorted unique blob IDs are
partitioned into chunks of 64. Each ns-refs64-v1 record has empty data and
exactly 64 refs except the last nonempty chunk. The leaf references chunk IDs.
Thus 2048 entries need at most 32 chunks, namespace payload remains <=32 KiB
and every CAS record still has <=64 direct references. The page kind is
`ns-page-fc2048-r64`; snapshot data is `namespace/radix-fc-v2/2048/refs64`.
These domains make incompatibility explicit; all six cross-format reads reject.
No automatic migration or production format promotion is implied.

Auxiliary pages use the existing Tx stage/flush/publication path. They must
be durable and reachable with their leaf before an atomic head is exposed.
GC follows their ordinary CAS edges. Decode checks chunk kind/data/shape,
global blob ordering, bounds, slots and canonical re-encoding. Namespace
page reads and auxiliary ref-page reads are reported separately. Iterative
radix order, branch packing, head generations, old snapshots, action source
resolution and local AC semantics remain unchanged.

Unique-content ladder depth 1024 contains 2046 entries/1023 blob IDs. It now
has one namespace leaf and 16 auxiliary pages rather than a long chain.
This structural success does not by itself prove the 25 ms latency criterion:
full-leaf decode/validation and auxiliary reads still consume CPU and memory.
The report includes all point-read negative controls and allocation/RSS costs.
Decoded paths can occupy much more than 32 KiB; the 128-record/1 MiB pending
bound does not imply a whole-process ByteBudget. Retain the compatible n6a
baseline: n9a is correctness-qualified but not promoted, because point reads
regress and the latency gate remains open. A follow-up should isolate path
expansion, canonical validation and reference-read costs; current phase
timers do not establish which of these causes dominates the regression.

Per host qualification: n6a 72 cases/267 calls, n8b 75/276, n9a 85/306.
Besides inherited namespace/codec tests, cover unique-ref boundaries,
canonical edit/revert, indirect-to-direct transitions with live old roots,
auxiliary GC/relocation, action/local-AC source resolution and six crash
points around pack/index/head publication. Ten new malformed or missing
reference-page cases reject; valid-hash corruption isolates codec checks.
Process-crash tests are not sudden-power-loss tests.

Performance uses five rotating-order blocks: shared/unique ladders at
depth 64/512/1024, directory chain 1024, flat shared 10k/1M/10M with edits
k=1/100/10000, and flat unique 10k. Each fixture also has an independent
fresh-clone lookup. Thirty additional rotating triples measure unique
ladder 1024 edit tails. Total per host: 255 matrix edits, 165 lookups, 90 tail
edits. Clone/fsync, validation and audits lie outside native operation time.
All 33 seeds and 33 final largest-k trees are fully audited per host, and
native semantic digests agree across formats. Within each format canonical
roots/counters agree across hosts. All outliers and raw receipts are retained.

Five-observation p95 equals max; tail p95 is nearest rank over 30. Native time
includes Store close; OS wall also includes launch. Trace scopes overlap.
Fresh clones/processes do not mean a cold physical device. Logical file
sizes do not measure device writes, filesystem journals or VHDX allocation.
SourceFs completeness, coherent ingress, owner-complete ByteBudget, full
composition and applicable stress/soak remain separate open M0 obligations.
CAS-only artifacts and default local AC remain; no output-base is introduced.
'''
for h,v in sums.items():
    tail=next(g for g in v['groups'] if g['study']=='tail' and g['version']=='n9a');lat=tail['metrics']['native_ms'];s+=f"\nMeasured {h} n9a deep tail: median {lat['median']:.3f} ms, p95 {lat['p95']:.3f} ms; the 25 ms subset criterion is {'met' if lat['p95']<=25 else 'not met'}. This is not a full G1 pass.\n"
p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';s=p.read_text(encoding='utf-8');marker='## Ворота\n';assert 'RFC v0.30' not in s
note='''Последний завершённый эксперимент: [namespace reference pages](namespace-refs/REPORT.md),
RFC v0.30. 1020 измерений, 464 qualification records и 132 полных аудита Windows/WSL.
n9a устраняет глубокую цепочку из-за 64 direct blob refs: 2046 entries помещаются
в один leaf + 16 ref pages. Полностью измерены edit/lookup/RSS и новый формат;
структурный выигрыш не заменяет 25 мс gate. Совместимый n6a сохранён базовым; n9a не принят общим форматом.
Полные G1/G2/M0 остаются открытыми.

'''
s=s.replace('Последний завершённый эксперимент:','Предыдущий завершённый эксперимент:',1).replace(marker,note+marker,1)
s=s.replace('нужен иной layout/ref budget. Порог25мс сохранён.', '[n9a reference pages](namespace-refs/REPORT.md) устранили цепочку (1 leaf + 16 ref pages), но p95 глубокой правки остаётся выше 25 мс и lookup регрессирует. n6a сохранён базовым; следующий probe должен разделить decode/validation/ref-read затраты. Порог 25 мс сохранён.')
s=s.replace('далее deep-path representation, полный SourceFs,','далее стоимость decode/lookup глубоких путей, полный SourceFs,')
p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'README.md';s=p.read_text(encoding='utf-8');idx=s.index('- [');s=s[:idx]+'- [Namespace reference pages: deep edits, point reads, memory and GC (Russian)](research/namespace-refs/REPORT.md), [replay](research/namespace-refs/REPLAY.md)\n'+s[idx:];p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';s=p.read_text(encoding='utf-8').replace('> Новый этап:','> Предыдущий этап:',1);p.write_text('> Новый этап: [страницы blob-ссылок namespace](namespace-refs/REPORT.md), RFC v0.30. Завершены 1020 замеров, 464 qualification records и 132 полных аудита Windows/WSL. Устранена цепочка из-за 64 direct refs; сохранены отрицательные результаты чтения, полный учёт памяти и 25 мс gate. Полный G1/G2/M0 открыт.\n\n'+s,encoding='utf-8',newline='\n')
print('Updated RFC v0.30, M0 ledger and indexes')
