"""Publish verified checkpoint findings into RFC and M0 ledger."""
import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
assert json.loads((HERE/'audit-result.json').read_text())['status']=='pass'
p=ROOT/'docs/architecture/RFC-001.md';s=p.read_text(encoding='utf-8');assert s.startswith('# RFC-001 v0.28:')
s=s.replace('# RFC-001 v0.28:','# RFC-001 v0.29:',1)
s=s.replace('Latest follow-up:', 'Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n'
s=s.replace(marker,marker+'\nLatest follow-up: [bounded WAL checkpoint policy](../../research/checkpoint/REPORT.md).\nSection34 records compatible cp0/cp1/cp2 Windows/WSL qualification, full timing\nand memory costs. No full G1/G2/M0 approval.\n',1)
s+='''
## 34. Bounded WAL and checkpoint cadence (v0.29)

[Protocol](../../research/checkpoint/PROTOCOL.md),
[full report](../../research/checkpoint/REPORT.md),
[replay](../../research/checkpoint/REPLAY.md) and
[independent audit](../../research/checkpoint/audit-result.json).
The study is complete: 530 measured edits, 336 qualification case records,
28 full independent tree audits, Windows x86_64 and WSL Linux x86_64 on SSD E:.
All three candidates preserve n6a namespace bytes, canonical IDs, old roots,
atomic head/generation commits, local CAS/AC, FULL durability and pack sync.
O3/fat LTO/native CPU remains enabled. Native Mac/ARM stays owner-deferred.

cp0 checkpoints before every CAS publish, with common instrumentation.
cp1 defers checkpoint while a conservative complete next-transaction reserve
fits. cp2 additionally checkpoints when the current WAL reaches 8 MiB.
The threshold is a trigger, not a hard WAL ceiling. All real peaks and all
timing outliers are retained. Retain the cp0/reference cadence in the common
baseline: neither deferral policy is promoted across platforms. cp1 improves
Windows bulk median but regresses WSL bulk and tail medians and tail p95.
cp2 improves Windows tail p95 but has no consistent cross-platform advantage.
The bounded policies remain qualified experimental alternatives; production
defaults and composition acceptance are not implied.

For quota Q, keep metadata reserve M=Q/4, main database cap D=M/4,
WAL cap W=M/2 and transaction reserve T=32+(D/4096)*4120+1 MiB.
Before pack append, require current WAL length+T<=W or complete a successful
TRUNCATE checkpoint. Check main DB<=D, SHM<=M/8, projected SHM<=M/8 and
other metadata<=M/8. Thus main DB+WAL+SHM+other metadata<=M. Existing
normal/maintenance pack admission stays unchanged. max_page_count alone
does not bound WAL. Inventory high-water observations cover logical file
lengths at publication boundaries, not physical volume allocation or a
continuous VFS trace.

This bound depends on pinned modern SQLite, fixed SQL transactions without
in-transaction savepoints/DDL/VACUUM, one coordinated writer, 4096-byte
pages, cache_spill OFF, auto-checkpoint OFF, synchronous FULL, and default
local unix/win32 VFS. Runtime checks inspect settings/VFS and both main/WAL
sector sizes (512..65536); the observed runtime is SQLite 3.54.1/4096 bytes.
External SQL writers and custom VFS are outside this qualified contract.
SQLite's WAL/page and SHM assumptions are linked in the report. An altered
transaction shape or VFS requires revalidation, not reuse of this arithmetic
as a universal SQLite quota theorem.

Tests cover Q 32/64/256 MiB and 4 GiB runtime facts; 4065 integer-MiB quota
equations; pinned SQL-reader rejection before pack growth, release/retry;
idle connections retaining WAL over writer processes until two forced
checkpoints; crashes around checkpoint, pack write/sync and index commit.
Old roots and integrity_check are verified after recovery. Process-crash
tests are not power-loss tests. Maintenance GC/relocation checkpoints stay.

Five rotating blocks cover flat 10k/1M/10M with k1/100/10000, depth 1024
and unique-content ladder 1024. Thirty rotating triples cover 10M/k100 tails;
five n6a/cp0 pairs expose instrumentation costs. Every edit uses a fresh
fsynced clone and verifies old/new values and head. Full seed hashes/audits,
final large/deep audits, all raw samples, source/build hashes and native
receipts are archived. Exact roots and algorithm counters match across all
variants and both hosts. Native timings include Store close; trace intervals
overlap and must not be summed indiscriminately.

This experiment does not repair the deep unique-content namespace layout.
The 25ms gate is unchanged. Continue with a representation that separates
namespace packing from blob-reference cardinality, then complete applicable
SourceFs, ByteBudget, composition and stress/soak acceptance evidence.
CAS-only artifacts and default local AC remain; no output-base is introduced.
G1/G2/G0/M0 remain open.
'''
p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';s=p.read_text(encoding='utf-8');marker='## Ворота\n'
note='''Последний завершённый эксперимент: [WAL/checkpoint](checkpoint/REPORT.md),
RFC v0.29. 530 измерений, 336 qualification records и 28 полных аудитов
Windows/WSL; cp1 сокращает checkpoint с проверкой запаса WAL до записи pack.
Цена — больший ограниченный WAL. cp1 ускорил Windows bulk, но ухудшил WSL
bulk/tail median; общий baseline сохраняет cp0. cp2 улучшил Windows tail p95.
CAS-ID и формат совместимы, FULL сохранён. Это квалификация отдельной
политики publish; целевая композиция, deep-tree 25 мс и полные G1/G2 ещё открыты.

'''
assert 'RFC v0.29' not in s;s=s.replace(marker,note+marker,1);p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'README.md';s=p.read_text(encoding='utf-8');line='- [Bounded WAL checkpoint policies: timing, memory, quota and recovery (Russian)](research/checkpoint/REPORT.md), [replay](research/checkpoint/REPLAY.md)\n';idx=s.index('- [');s=s[:idx]+line+s[idx:];p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';s=p.read_text(encoding='utf-8');s=s.replace('> Новый этап:', '> Предыдущий этап:',1);p.write_text('> Новый этап: [ограниченный WAL и частота checkpoint](checkpoint/REPORT.md), RFC v0.29. Завершены 530 замеров, 336 qualification records и 28 полных аудитов Windows/WSL. Сохранены формат/CAS-ID, FULL и atomic heads; измерены выигрыш времени и рост WAL. Глубокие каталоги и полный G1/G2/M0 остаются открытыми.\n\n'+s,encoding='utf-8',newline='\n')
print('Updated RFC v0.29, M0 ledger and report indexes')
