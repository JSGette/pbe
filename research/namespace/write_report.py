"""Render frozen measurements and append the scoped RFC/acceptance decision."""
import argparse,json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--report-only',action='store_true');args=parser.parse_args()
all_data=json.loads((HERE/'summary.json').read_text(encoding='utf-8'));hosts=all_data['hosts']
def get(host,count,group):return next(r for r in hosts[host]['groups'] if r['count']==count and r['group']==group)
def num(v):return f'{v:.3f}'
def table(headers,rows):return '| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |\n'+''.join('| '+' | '.join(map(str,row))+' |\n' for row in rows)
main=[]
for count in [10000,1000000,10000000]:
    for host in ['windows','wsl']:
        r=get(host,count,'edit-1');b=get(host,count,'matched-rebuild');e=get(host,count,'matched-edit');main.append([host,f'{count:,}',num(r['native_ms']['median']),num(r['native_ms']['p95']),num(r['rss_mib']['median']),r['page_reads']['median'],num(e['native_ms']['median']),num(b['native_ms']['median']),num(b['native_ms']['median']/e['native_ms']['median'])+'×'])
rows=[]
for host in ['windows','wsl']:
    for r in hosts[host]['groups']:
        rows.append([host,r['count'],r['group'],r['native_ms']['n'],num(r['native_ms']['median']),num(r['native_ms']['p95']),num(r['process_ms']['median']),num(r['rss_mib']['median']),num(r['rss_mib']['max']),r['page_reads']['median'],r['encoded_bytes_staged']['median']])
gates=[]
for host in ['windows','wsl']:
    ratio=get(host,10000000,'edit-1')['page_reads']['median']/get(host,1000000,'edit-1')['page_reads']['median'];latency=max(get(host,n,'edit-1')['native_ms']['p95'] for n in [10000,1000000,10000000]);deep=get(host,1024,'depth-edit')['native_ms']['p95']
    gates.append(dict(host=host,flat_worst_p95_ms=latency,flat_25ms=latency<=25,page_access_growth=ratio,growth_3x=ratio<=3,depth1024_p95_ms=deep,depth_25ms=deep<=25))
text='''# P01: канонический страничный namespace до 10M записей

Проверен новый ограниченный native-кандидат n3: упорядоченный индекс логических
путей хранится непосредственно в общем CAS, sparse edit переписывает путь страниц
и атомарно публикует snapshot/head/generation. Артефакты и local AC сохраняют
модель без output base. Это исследование структуры метаданных, не готовый SourceFs
и не завершение P01/P02/G1 или M0.

На каждой системе завершены 42 qualification case records, 1591 измеренный sample
(1441 исходный +50 парного/depth-контроля +100 изолированного retention), включая реальные метаданные
10k/1M/10M, 10k правок и1000 последовательных снимков. Полные проверки читают
каждую запись исходных, stress и конечного history-дерева; дополнительный аудит
проверяет все записи каталога, CAS edges, bindings и достижимую совокупность.

## Основные результаты

Время — native milliseconds, RSS — OS peak процесса в MiB. Sparse n=100 на
размер; matched n=5 на сторону. Ratio ниже сравнивает две matched-медианы,
не делит медленное перестроение на лучший одиночный sample.

'''+table(['Хост','Записей','Правка median ms','p95 ms','Peak RSS median MiB','Page accesses median','Matched edit median ms','Matched rebuild median ms','Rebuild/edit'],main)+'''
Это поддерживает использование структурного sharing для широкого дерева:
точечный путь не должен перечислять весь namespace. Контроль перестроения
создаёт те же канонические записи и требует той же durable CAS-публикации.
Сравнение не измеряет полноценную сборку, filesystem discovery или компилятор;
его нельзя переносить на скорость относительно Bazel. Исторический
[Bazel benchmark](../bazel-comparison/REPORT.md) имеет собственную область вывода.

## Границы и решения по порогам

'''+table(['Хост','Flat worst p95 ms','≤25 ms','1M→10M page accesses','≤3×','Depth1024 p95 ms','≤25 ms'],[[g['host'],num(g['flat_worst_p95_ms']),g['flat_25ms'],num(g['page_access_growth']),g['growth_3x'],num(g['depth1024_p95_ms']),g['depth_25ms']] for g in gates])+'''
Глубокая цепочка — отдельный отрицательный performance result: absolute path
prefixes удлиняют страницы, а попытки collapse повторно читают малые поддеревья.
Глубина1024 функционально проходит без рекурсии Rust, но эта форма индекса не
получает общего допуска по latency. Следующая оптимизация должна сравнить
относительные prefixes, сводку размеров/refs для collapse либо иерархический
directory index с тем же каноническим oracle. Порог25ms не изменён.

Решение M0: сохранить canonical paged CAS и immutable snapshots как проверенное
направление для плоского namespace; n3 не выбирать окончательным tree format.
Полный SourceFs, parent/type traversal, BUILD observations, overlays/renames,
live ingress/provenance и platform capability matrix остаются открытыми.
Два равных scan по-прежнему не означают атомарный live snapshot, как доказано
в [предыдущем этапе](../capture/REPORT.md). Mac/ARM отложены владельцем.

## Что именно реализовано

- Compressed radix по folded ASCII path, nibble alphabet с terminal0; точный
  регистр хранится в entry. Alias другого регистра отклоняется.
- Leaf≤128 entries,32KiB payload,64 distinct refs; branch≤17 children,
  maximal common prefix, counts и CAS IDs. File/directory/symlink и executable
  входят в идентичность; symlink хранится как sealed target, не следует host FS.
- Path≤4096 bytes/1024 components. Builder, update, collapse и range используют
  heap stacks. Правильность проверяется независимым кодеком и map oracle,
  включая split/collapse, shuffled edits, возврат к исходному корню и ref limits.
- Pending write≤128 records/1MiB; промежуточные страницы могут быть durable,
  но не связаны с новым head до общей финальной транзакции. Generation защищает
  от stale editor и ABA. Незавершённые candidates доступны для GC.
- Reused s3 indexed put, canonical256-bit IDs, SQLite WAL/FULL, packs, writer
  lock и reader lifetime guards. Namespace profile допускает Q≤4GiB с Q/4
  reserve, Q/16 arena; composition остаётся≤1GiB. Actual SQLite cache8MiB,
  temp_store=MEMORY, spill off. Q не означает выделение4GiB RAM.
- Point adapter подключает индекс к существующим action execution/local AC;
  old/new contexts сохраняют собственные результаты после source edit.

## Проверки отказов и старых представлений

42 records на хост включают4GiB admission;208 randomized mutations; root revert;
ABA/stale generation; alias/missing delete/path/type/flags;0/1/64/65/128/129
leaf boundaries; collapse до пустого дерева; semantic kinds/mode; depth1/16/128/1024;
seek/replay32/128/1024; шесть crash boundaries; незавершённый flush;
quota rejection/retry;8 и16 held readers при head change/unbind/GC/relocation;
missing/corrupt page; существующий action/AC путь. Это число records, не число
независимых статистических повторов. Все ожидаемые ошибки имеют exit receipts.

## Методика и сохранённые неудачи

Один Windows x86_64 host, WSL x86_64 на том же компьютере. NTFS и ext4 VHDX
на SSD E:. Native Rust1.94.0, O3/fat LTO/codegen-units1/native CPU;
MSVC /O2 /Ob3 /arch:AVX2 и Linux -O3 -march=native -mtune=native.
Контроль версии/флагов/бинарника находится в build receipts.

Измерения выполняются последовательно, без параллельной сборки/копирования/
хеширования. Каждый вызов — fresh process с тёплым OS cache. Нет device-cold
claim. Native wall включает open/recovery и durable operation; process wall
добавляет запуск и завершение. ACK даёт OS peak RSS до выхода. Rust counters
считают requested bytes и не покрывают native SQLite/allocator/kernel memory.
Page accesses считают обращения алгоритма через page(), включая pending hits,
но исключают snapshot load и повторную проверку записей внутри put(). Поэтому
нулевой счётчик у generated rebuild не означает нулевое чтение: фактические
CAS bytes отдельно в pack_read_bytes. Encoded staged bytes могут включать дубликаты и discarded
intermediate pages, поэтому не равны физическим SSD writes. Hardware power-loss
и owner-complete ByteBudget здесь не доказаны.

Все10M имён/семантических entries действительно сериализованы в CAS; это не
10M host files и не10M уникальных payloads: исходные blobs намеренно разделяются.
Generation input не включает сканирование workspace. Журнал и Python-oracle
вне native timer; harness сохраняет growing rows.json после каждого вызова,
что создаёт межвызовный I/O. Нет child sampler с периодом1ms.

Пять блоков дают100 k1,5 k10,5 k100,5 rebuild, по5 seek/ordinal на окно,
один k10k stress на размер; затем1000 последовательных правок10M с проверками
old roots на100/1000. p95 — nearest rank, при n=5 это maximum, не надёжная
оценка долгого хвоста. Первичная warm-existing rebuild-control находится после
matching edit в одном CAS: изменённые страницы уже существуют. Этот перекос
зафиксирован; дополнительный matched-control использует два одинаково созданных
CAS, одинаковые новые bytes, чередует порядок и проверяет root/catalogue/pack
size после каждой пары. Дополнение сформулировано после первых10k/1M timings,
до дополнительных измерений. Исходные данные и пороги сохранены.

n1 не собрался из-за bool/Result mismatch в name_valid. n2 прошёл41 qualification,
но первая4GiB запись была отклонена старым1GiB storage guard. n3 исправляет только
namespace admission и добавляет соответствующий тест; неуспешные кандидаты не
переписаны. Первоначальный глубокий Python oracle повторно вычислял symbols;
локальный cache ключей ускорил только verifier, native timing не менялся.

## Retention и место

Сырые history checkpoints и полный reachability audit находятся в summary.json.
Отношение pack bytes к ВСЕМ catalogue bytes в history-checkpoints — диагностическое:
каталог включает промежуточные недостижимые страницы. Для вывода о sharing ниже
используется union записей, достижимых от всех B bindings, каждый CAS ID один раз.
Owned-file lengths — логический размер файлов, не filesystem allocation,
не объём реально записанных NAND bytes. В этих stores сохранены также stress
roots; это не изолированный100-snapshot low-overlap acceptance test исходного P01.

'''
space=[]
for host in ['windows','wsl']:
    for r in all_data['catalog_audits'][host]:space.append([host,r['count'],r['records'],r['reachable_records'],r['unreachable_records'],num(r['unique_reachable_bytes']/(1<<20)),num(r['pack_to_reachable']),num(r['owned_files_to_reachable'])])
text+=table(['Хост','Entry scale','Records','Reachable','Unreachable','Unique live MiB','Pack/live','Owned/live'],space)
text+='''
Большие EditBatch в n3 применяют ключи последовательно. Это создаёт множество
промежуточных ветвей: при flush они попадают в CAS, хотя финальный snapshot их
не использует. Например, stress-изменение всех10k entries может оставить
десятки тысяч недостижимых записей до GC. Сильный amplification в таблице нельзя
скрывать отношением pack/all-catalogue=1. Для следующего кандидата нужны coalesced
batch updates и отдельная проверка GC/compaction cost; n3 не фиксируется как
окончательный формат или bulk-update implementation.
'''
isolated=[]
for host in ['windows','wsl']:
    r=hosts[host]['isolated_retention'];isolated.append([host,r['roots'],r['records'],r['unreachable_records'],num(r['unique_reachable_bytes']/(1<<20)),num(r['owned_logical_to_live']),num(r['allocated_files_to_live']),r['allocated_files_to_live']<2])
text+='''
Отдельный fresh10M store содержит ровно100 сохраняемых roots (initial+99 sparse
edits), без stress-корней. Проверены каждый старый снимок и все entries последнего.
Следующая таблица проверяет sharing-target<2× в области реально выделенных
extents принадлежащих CAS файлов. Windows использует FileStandardInfo AllocationSize,
WSL — st_blocks×512. Включены SQLite, packs, policy/lock files; исключены глобальные
FS metadata/journal, SSD write amplification и host allocation WSL VHDX.

'''+table(['Хост','Roots','Records','Unreachable','Unique live MiB','Logical/live','Allocated/live','<2× extents'],isolated)
text+='''
## Полная таблица измерений

Все значения wall в ms; память в MiB. Подробнее CPU, Rust allocation peak,
pack reads, pending/stack peaks и распределения: [summary.json](summary.json).

'''+table(['Host','Scale/depth','Operation','n','Native median','Native p95','Process median','RSS median','RSS max','Page accesses','Staged bytes'],rows)
text+='''
## Воспроизведение и доказательства

[Протокол](PROTOCOL.md), [replay](REPLAY.md), [native index](namespace.rs),
[API](namespace_api.rs), [independent oracle](nsmodel.py),
[qualification](qualify.py), [benchmark](benchmark.py), [matched](matched.py),
[catalogue audit](catalog_audit.py), [raw audit](audit.py),
[результат общего аудита](audit-result.json).
[Windows archive](evidence/windows.zip) / [manifest](evidence/windows-manifest.json),
[WSL archive](evidence/wsl.zip) / [manifest](evidence/wsl-manifest.json),
[полный журнал действий](../activity/actions.jsonl).
Пакеты содержат source/build provenance, failed candidates, control inputs,
stdout/exit/ACK receipts и проверки. Большие DB/packs воспроизводятся на SSD.

M0 остаётся открытым по [ведомости](../M0-GATES.md). Исследование не закрывает
полный P01/P02, native Mac/ARM, G2 memory accounting, общий phase-free interpreter,
остальные gate decisions или long-lived stability. Условность S14 сохранена:
24h обязательны перед production stability claim, но не объявлены безусловным
календарным остатком M0.
'''
(HERE/'REPORT.md').write_text(text,encoding='utf-8',newline='\n')
if args.report_only:
    print(json.dumps(dict(gates=gates,groups=len(rows),report_bytes=(HERE/'REPORT.md').stat().st_size),ensure_ascii=False));raise SystemExit(0)
section='''\n\n## 31. Paged namespace scale and retained snapshots (v0.26)

The [native P01 namespace study](../../research/namespace/REPORT.md) persists
10k/1M/10M actual semantic path entries in canonical compressed radix CAS pages,
with bounded shared payloads. It qualifies explicit-stack edits/seek, generation
fencing, old readers and final-root publication on Windows/WSL. It is an ordered
path index, not complete filesystem traversal or trustworthy live ingress.

The wide-index results support structural sharing; depth1024 exposes a latency
failure and repeated collapse work. Retain the paged-CAS direction, but do not
freeze n3 as the production tree format. Relative prefixes/collapse summaries
or directory-local indexing need matched evaluation with the same oracle.
The proposed25ms and3x gates are unchanged; see report for per-host results.

The initial rebuild control benefits from already-present changed pages; it is
retained and explicitly distinguished from supplemental equal-state paired CAS
controls. All failed candidates, full-entry audits and raw statistics remain.
1591 measured samples and42 qualification records per host do not close full
P01/P02 or G1. The source coherence negative control in section30 still applies.
CAS/local AC stay enabled by default, with no output-base analogue.

Remaining G1 work includes the deep/wide representation decision, complete
SourceFs semantics/capabilities and consistent source ingress. Main-store
retention includes stress roots. An additional fresh10M store retains exactly100
roots and compares logical and allocated-file bytes to unique reachable CAS bytes;
its extent scope excludes global filesystem metadata/journal and host VHDX blocks.
Native Mac/ARM validation remains explicitly deferred. The full G0 and original
S14/section15.5 interpretations are unchanged.
'''
p=ROOT/'docs/architecture/RFC-001.md';s=p.read_text(encoding='utf-8');assert '## 31.' not in s;s=s.replace('RFC-001 v0.25:','RFC-001 v0.26:',1);at=s.index('Latest follow-up:');s=s[:at]+'''Latest follow-up: [canonical paged namespace to10M entries](../../research/namespace/REPORT.md).
Section31 records scale, matched durable controls, retained snapshots and the
deep-path latency limitation; full G1 remains open.

Previous follow-up:'''+s[at+len('Latest follow-up:'):];p.write_text(s+section,encoding='utf-8',newline='\n')
p=ROOT/'README.md';s=p.read_text(encoding='utf-8').replace('Adapted RFC v0.25','Adapted RFC v0.26',1);needle='- [Batched source ingress';at=s.index(needle);s=s[:at]+'- [Canonical paged namespace to10M entries: sparse edits, seek, retention and deep-path limits (Russian)](research/namespace/REPORT.md), [replay](research/namespace/REPLAY.md)\n'+s[at:];p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';s=p.read_text(encoding='utf-8');s=s.replace('> Новый этап:','> Предыдущий этап:',1);p.write_text('> Новый этап: [страничный CAS namespace до10M записей](namespace/REPORT.md), RFC v0.26. На хост:42 qualification records,1591 samples, полный аудит записей и CAS-графа; matched durable controls и1000 старых snapshots. Плоское дерево проверено, глубина1024 даёт отрицательный latency result. Полный G1/M0 остаётся открытым.\n\n'+s,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';s=p.read_text(encoding='utf-8');lines=s.splitlines();idx=next(i for i,l in enumerate(lines) if l.startswith('| G1 /'))
lines[idx]='| G1 / P01–P02 | [s3 ingress/edits](capture/REPORT.md), [n3 paged namespace](namespace/REPORT.md): фактически сохранённые10k/1M/10M entries, bounded iterative pages, same-root oracle, seek/replay,42 qualification records и1591 timing samples/host;1000 snapshots,8/16 readers, faults/quota, matched durable controls. | Flat scale evidence есть; depth1024 latency miss требует решения по representation/collapse. Полный parent/traversal/BUILD/overlay контракт, source provenance/cooperating ingress и capability matrix остаются открытыми. Два равных live scan могут принять несуществовавшее целое дерево. CAS edits не являются автоматическим capture workspace; native Mac/ARM отложены. G1 не pass. |'
s='\n'.join(lines)+'\n';s=s.replace('CAS edits](capture/REPORT.md) проверены; далее P01 масштаб/структурное sharing,','CAS edits](capture/REPORT.md) и [paged scale](namespace/REPORT.md) проверены; далее deep-path representation, полный SourceFs,');s=s.replace('v0.25','v0.26',1);p.write_text(s,encoding='utf-8',newline='\n')
print(json.dumps(dict(gates=gates,groups=len(rows),report_bytes=(HERE/'REPORT.md').stat().st_size),ensure_ascii=False))
