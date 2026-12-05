"""Render the audited study and integrate its bounded decisions into the RFC."""
import json,re,statistics
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];s=json.loads((HERE/'summary.json').read_text());hosts=s['hosts'];w=hosts['windows'];l=hosts['wsl']
def fmt(n,d=2):return f'{n:,.{d}f}'.replace(',',' ')
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+''.join('| '+' | '.join(map(str,row))+' |\n' for row in rows)
p03=[]
for host,h in hosts.items():
    for backend in ['sqlite','rocks']:
        v=h['p03'][backend];p03.append([host,backend,fmt(v['baseline_100m_uniform_ops_s'],0),fmt(v['tuned_100m_uniform_ops_s'],0),fmt(v['mixed_nodes_s'],0),fmt(statistics.median(v['lifecycle_process_seconds'])),fmt(v['uniform_peak_rss_mib'])])
p04=[]
for host,h in hosts.items():
    for name,v in h['p04'].items():
        if not isinstance(v,dict):continue
        p04.append([host,name,v['n'],fmt(v['lookup_p95_ms']),fmt(v['operation_median_ms']),fmt(v['peak_rss_mib'])])
p05=[]
for host,h in hosts.items():
    for name,v in h['p05']['million'].items():p05.append([host,name,fmt(v['seconds']),fmt(v['rss_mib']),v['executed'],v['max_wait_rows']])
cancel=[]
for host,h in hosts.items():
    for name,v in h['p05']['p05-epoch-scale-v7'].items():cancel.append([host,name,fmt(v['cancel_median_ms'],3),fmt(v['cancel_max_ms'],3),v['stored_wait_rows'],fmt(v['reap_max_ms'],3)])
fair=[]
for host,h in hosts.items():
    for name,v in h['p05']['fairness'].items():fair.append([host,name,fmt(min(v['p95_ms_by_block']))+'–'+fmt(max(v['p95_ms_by_block'])),fmt(max(v['normalized_ratio_by_block'])),str(v['all_within_2x'])])
async_rows=[]
for host,h in hosts.items():
    for key,v in h['p05']['async']['profiles'].items():async_rows.append([host,key,fmt(v['median_ms']),fmt(v['peak_rss_mib']),v['observed_active_workers'],str(v['rss_within_profile'])])
rss_growth=[]
for host,h in hosts.items():
    for key,v in h['p05']['sparse'].items():rss_growth.append([host,key,fmt(v['1000000']['rss_median_mib']),fmt(v['100000000']['rss_median_mib']),fmt(v['rss_growth_100m_over_1m']*100)+'%'])
io=[]
for backend,v in l['io'].items():
    for component,value in v['components'].items():io.append([backend,component,fmt(value/(1<<20))])
report=f'''# P03–P05: native storage, selective reader и дисковый evaluator

2026-12-05, Windows x86_64 и Linux x86_64 в WSL, SSD E:.
Выполнена расширенная исследовательская кампания P03–P05: настоящие базы до
100M записей, миллионные графы, 10M dependency edges, выборочные 1MiB chunks,
отмена, lifetime/GC, I/O workers, сбои и независимые оракулы.
**G2 не объявляется пройденным; M0 остается открытым.** Полная карта требований
и непроверенных границ находится в [ACCEPTANCE](ACCEPTANCE.md).

Главные решения: сохранить SQLite reference; не переносить в концепцию
поштучное удаление всего графа как условие пользовательской отмены; проверять
byte reservation до загрузки relocation batch. Положительные результаты
могут обосновывать следующий прототип, но не снимают отрицательные пороги.

## Что проверено и где лежат данные

Архивы [Windows](evidence/windows-final.zip) и [WSL](evidence/wsl-final.zip), их manifests,
[summary.json](summary.json), [audit.py](audit.py), [REPLAY](REPLAY.md) и
[журнал каждого действия](../activity/actions.jsonl) включены в PoC ветку.
Отдельный Python audit выполнил **{s['audit_checks']:,} проверок** и сверил
**{w['native_commands']+l['native_commands']:,} native process receipts**.
Разделение по хостам: {w['native_commands']:,} / {l['native_commands']:,}.
Сохранены stdout, argv, exit codes, OS CPU/peak RSS/I/O, source hashes,
compiler flags, версии и все попытки с отрицательным результатом.

На каждом хосте выполнены 10 000 seeded typed DAG cases и еще 10 000 seeded
сценариев с настоящими асинхронными потоками. Это **40 000 seed-host runs**,
а не 40 000 различных seeds: одинаковые наборы повторены на двух платформах.
Дополнительно — регрессии v4/v5/v8/v9, process-fault/lifetime/GC cases и
10 000 seeds конечной epoch-модели (800 000 assertions на запуск).
Модель не считается настоящей многопоточной гонкой или исчерпывающим proof.

## Стенд и честная граница измерений

Данные, сборки и tooling находятся на NVMe E:, WSL ext4 — в VHDX на E:.
Основная серия timed workloads запускалась последовательно между хостами;
correctness-only корпусы могли идти параллельно. Исходный P05 wrapper handoff
имел перекрытие2,78s, хотя native UTC показывал разрыв. Поэтому весь117-row
набор повторен с fresh fixtures на каждом хосте, строго после завершения
предыдущей обертки; основной анализ использует `p05-scale-v4-recheck`.
Старые234 rows и первоначальные архивы сохранены, новый набор выбран по
критерию протокола, а не по лучшим timings.
Audit сохраняет {len(s['timing_order_proof']['guest_utc_backsteps'])} обратных UTC-шагов;
длительности получены Rust Instant/Python perf_counter. Последовательность
проверена по causal start/finish и Windows-host границам WSL launches.
O3, fat LTO, один codegen unit, native CPU;
MSVC `/O2 /Ob3 /arch:AVX2`, GCC `-O3 -march=native -mtune=native`.
Rust1.94.0, rusqlite0.43.0/bundled SQLite, rocksdb0.25.0/librocksdb-sys0.19.0+11.8.1;
точные зависимости и compiler output находятся в snapshots Cargo.lock/build.json
и [dependency ledger](dependencies.json).
RocksDB без compression; SQLite WAL/FULL/mmap0, Rocks WAL/sync=true.
Все данные генерируются детерминированно, чтение проверяет checksum и bytes.

Peak RSS относится к native процессу; page cache ОС и host/VHD cache WSL в
него не входят. Rust allocation counters не включают C++ allocator overhead;
SQLite/Rocks memory estimates частично перекрываются и не складываются в
«точный общий бюджет». Измеренный RSS и полноценная ByteBudget — разные доказательства.
Ниже timings относятся к указанным кандидатам, а не автоматически к текущему v9.

## P03: одинаковый pack protocol, два backend

v2 содержит 198 scale/lifecycle rows на хост. v6 добавляет 397 rows:
100M baseline копируется с проверкой хешей; SST перестраиваются с Bloom10bit,
partitioned filter и two-level index; backend order чередуется, warmup сохранен.
Проверены uniform/sequential/Zipf .8/1.2, 1/4/16/64 настоящих submitter threads,
95/5 и 50/50 read/write, caps32/96/256MiB, три fresh lifecycle repeats.
Submitters обслуживаются одним bounded DB actor; это не 64 одновременных writer.

Медианы, uniform100M full reads; lifecycle — сумма process wall полного
сценария одного повторения, включая open/close и compaction. Смешанные writes
содержат 70%32B/20%128B/9%1KiB/1%64KiB, batch1024; единица — nodes/s.

{table(['Хост','Backend','v2 reads/s','v6 reads/s','mixed nodes/s','lifecycle s','v6 uniform RSS MiB'],p03)}

SQLite/Rocks lifecycle ratio: Windows **{fmt(w['p03']['lifecycle_sqlite_over_rocks'],3)}**,
WSL **{fmt(l['p03']['lifecycle_sqlite_over_rocks'],3)}**. Это не обосновывает смену
reference backend по правилу >20% в пользу RocksDB. См. [ADR-002](ADR-002.md).
Windows full uniform read не достиг ≥100k/s; WSL SQLite достиг его в этом
профиле. Mixed writes превышают ≥20k nodes/s. Падение tuned RocksDB сохранено:
неудачная настройка не замещает baseline и не доказывает, что RocksDB вообще медленный.
Причина регрессии partitioned/Bloom-конфигурации отдельно не установлена.

Количество RSS observations выше заданного профиля в baseline+tuned:
Windows **{len(w['p03']['profile_exceedances'])}**, WSL **{len(l['p03']['profile_exceedances'])}**.
Список конкретных arms сохранен в summary. Главная граница: adapter использует
8-byte logical key → 48-byte locator. Это исследование экономики KV+pack,
не production CAS с 256-bit RecordId и отдельным logical binding.

### Ошибки, publication, reader pins и крупные записи

Faults после pack write/sync и до/после DB commit проверяют all-or-nothing
record/edge/binding в свежем процессе. Сохраняются corrupt/missing pack,
quota, interrupted relocation/retry. Два реальных reader pin удерживают старый
pack через relocation; GC удаляет его только после последнего close/death.
Это coarse shared store epoch, не окончательная per-root GC policy.

1MiB boundary обнаружил настоящий дефект v6: relocation сначала загружал
64MiB payload, затем проверял атомарный batch. При профиле32MiB RSS достиг
72,47MiB Windows / 77,50MiB WSL и операция завершилась ResourceExhausted.
v9 проверяет размеры locators до чтения и ограничивает payload window budget/16.
Обе платформы прошли 1MiB relocation на caps32/96/256MiB с RSS внутри профиля.
После изменения повторены все store publication/recovery/lifetime regressions.

В WSL test-only libc shim вернул ENOSPC при записи metadata после нового
pack write+fsync: старая публикация сохранилась, новая отсутствовала у обоих
backend. Это настоящее прохождение error path с errno, но не заполнение
тома и не power-cut test. Quota адаптера ограничивает pack, не весь storage.

### Записанные байты, отдельно от скорости

Отдельные 12 WSL traced operations: ingest/update/delete/relocate/GC/compact.
Все successful write-family syscall return bytes классифицированы по файлам;
тексты traces сжаты и сохранены. Их timings не включены в latency comparison.

{table(['Backend','Компонент','Записано MiB'],io)}

Суммарные syscall writes / canonical key+payload двух ingestions:
SQLite **{fmt(l['io']['sqlite']['syscall_write_amplification'])}×**,
RocksDB **{fmt(l['io']['rocks']['syscall_write_amplification'])}×**.
Это ниже5× на данном trace, но не квалифицирует block-device/NAND write
amplification, журналы ФС, иные shape или Windows parity. Stored file size
не использовался как замена накопленных writes.

## P04: большие values и выборочное потребление

Использован байтово неизменный original Store, отдельно от P03 adapter.
Root содержит manifest64×1MiB. На обоих хостах root
`{w['p04']['root']}` одинаков. Для 0/1/3/64 chunks получено ровно1+N
record reads и NMiB payload; Python проверяет независимый combined SHA-256.
Проверены wrong context, invalid index с освобождением lease, порча выбранного
chunk, доступ к другому правильному chunk, repair/revocation/retained binding/GC.

{table(['Хост','Режим','N','root p95 ms','операция median ms','RSS MiB'],p04)}

`cache_uncontrolled` означает fresh native process без принудительного удаления
file cache; эти пять наблюдений нельзя переименовать в гарантированный warm
или cold режим. `guest_cold`: до каждого вызова WSL checkpoint/fsync/fadvise,
`mincore` подтвердил0 resident pages; квалифицированы **{l['p04']['qualified_guest_cold']}/10**.
Windows OS cold, Windows host cache/VHD и SSD cache не контролировались.
Root lookup, выбранные chunks, open и release сохранены раздельно.
Логическая селективность не доказывает отсутствия лишних физических page reads
у SQLite layout с крупными inline payload: process I/O также сохранен.
Standalone ≤1ms warm / ≤5ms cold не закрывается этой таблицей.

Ранее [depth1M/unrelated100M reader](../g2/REPORT.md),
[lease cost](../lease-cost/REPORT.md) и [distinct-root groups](../multipin/REPORT.md)
остаются отдельными доказательствами. Их batching ratios не являются ускорением
полной сборки и не устраняют стоимость первого acquire.

## P05: настоящий evaluator и масштаб

Нерекурсивный typed interpreter хранит tickets, frames, ready и waits в SQLite;
limited notification chunks128, transaction quantum1024. RAM control использует
SQLite in-memory с той же схемой. WAIT v4 — subscriber threshold barrier;
реальное отложенное файловое I/O добавлено отдельно в v9.
Integer stream агрегируется без materialization списка; это ограниченный тип,
не произвольный Starlark/provider frontend.

{table(['Хост','Demand–requesters','RSS1M MiB','RSS100M MiB','Рост'],rss_growth)}

Inventory здесь действительно содержит до100M definitions; demanded subgraph
остается1k/10k. Значения — медианы трех повторов; критерий роста RSS ≤10%
проверяется по каждой строке, а не по усреднению разных demand sizes.

{table(['Хост','Граф1M','Время s','RSS MiB','Выполнений','Max waits'],p05)}

10M inner bipartite edges плюс10k root edges и100k diamonds проверены отдельным
closed-form oracle, включая exact producer executions; результаты в summary.
Это число dependency requests, не10M одновременно живых wait rows.
Циклы2/100k и missing/fail заканчиваются ошибкой с очисткой ожиданий.
Выявление cycles при quiescence не является универсальным online cycle witness.

### Отмена: найденный дефект и два разных вида завершения

v4 после последнего detach продолжал создавать demand по цепочке: cancellation
drain **{fmt(w['p05']['cancel_v4_ms'])}ms Windows / {fmt(l['p05']['cancel_v4_ms'])}ms WSL**.
v5 остановил admission/execution, но физический проход по1,9M waits остается
медленным (все пять повторов сохранены). Поэтому sweep отклонен как граница
пользовательской отмены. v7 атомарно закрывает epoch и увеличивает generation;
новые/запоздалые ответы старого поколения не принимаются даже после reopen.
Наличие другого subscriber сохраняет общую работу.

{table(['Хост','Сценарий','Fence median ms','Fence max ms','Оставлено rows','Reap max ms'],cancel)}

Fence включает durable transaction и отключение всех64 root subscribers.
Raw old-generation rows остаются на диске и показаны отдельно; затем отдельный
reap очищает таблицы и делает checkpoint. File vacuum/возврат места ОС не измерен.
Пять повторов не устанавливают production p99. v9 повторно проверяет generation
и unresolved state для success/error/duplicate I/O completions.

### Fairness и workers

Десять tiny const jobs добавлены к million chain/hot graph. Baseline isolated
p95 умножается на8 для заданной1/8 event share. Ниже диапазон batch p95 по
пяти блокам и худшее нормированное отношение; raw latencies не отбрасывались.

{table(['Хост','Граф–policy','Batch p95 ms','Max normalized ratio','Все ≤2×'],fair)}

Event share не равен CPU-time share: цена шага неоднородна, результат доступен
после commit. Поэтому даже успешное число — диагностический результат,
а не квалификация production scheduler fairness. FIFO и reserved сохранены
вместе с полным временем фонового графа.

В v9 реальные workers читают файл32B, проверяют bytes, ждут2ms и выполняют1000
SHA-256 iterations. Очереди pending/completed имеют capacity2W каждая, active≤W.
Metadata actor остается один. 256 независимых I/O producers /64 requesters,
три блока; профиль–workers в первой колонке. Million shared I/O дополнительно
проверяет ровно одно I/O execution при1M parents.

{table(['Хост','MiB–workers','Median ms','RSS MiB','Peak workers','RSS≤cap'],async_rows)}

При атомарном значении1MiB получен правильный результат; запрос128MiB под
профилем64MiB возвращает ResourceExhausted до payload allocation. Это фиксированная
reservation, не owner-complete ByteBudget. Restart in-flight I/O, scheduler-wide
quota, большой sparse-random stress и композиция с shared CAS/AC не выданы за pass.

## Сохраненные неудачные попытки

- Сборки v1/v3 и первый WSL bootstrap не прошли; исправления feature/API/include
  сохранены в журнале, зависимости не подменены незаметно.
- Первый P04 cleanup oracle ошибочно ожидал удаления revoked binding. Revocation
  прекращает admission, но retained binding владеет данными. Исправлен тест;
  отдельно удален binding, затем проверен GC. Original Store не изменялся.
  Тело этой неудачной Python-версии не было скопировано до исправления;
  сохранены ее hash и execution logs. Native snapshot и исправленный oracle сохранены.
- Первая Windows команда Bloom имела неправильное shell-quoting environment.
  Она исключена из tuned prerequisite и повторена с явным subprocess environment.
- v6 relocation нарушал32MiB профиль на1MiB chunks; v9 исправляет pre-read admission.
- Первый WSL ENOSPC helper искал `.sqlite-wal` вместо фактического `.db-wal`.
  Он не инжектировал ошибку; попытка сохранена, корректный v9b запуск независим.
- v4 и v5 cancellation, tuned RocksDB и любые budget/latency misses остаются
  отрицательными результатами, а не удаленными outliers.
- Первый serial-order audit ошибочно сортировал guest UTC; выявлены обратные
  шаги часов. Затем обнаружена неоднозначная ранняя граница Windows/WSL wrappers;
  основной P05 scale полностью повторен, как описано выше.

## Изменения концепции и оставшиеся критерии

CAS и локальный AC остаются включенными по умолчанию. Нет output base или
bazel-out/bazel-bin аналога; файлы fixture не являются продуктовым output tree.
SourceFs/CAS amendment владельца сохранен. Перенос pack обязан получать byte
reservation до чтения; cancellation имеет durable logical boundary и отдельный
physical reclaim; async completion проверяет epoch, ticket generation и state.

Выбор SQLite — ограниченное решение reference, не завершение окончательной
CAS-схемы. Не закрыты полный owner accounting, Windows/device cold, power-cut
durability, все quota/backpressure/recovery composition и CPU-time fairness.
Mac/ARM отложены владельцем. Общие S01–S20/24h soak/G0 review остаются в
[ведомости M0](../M0-GATES.md). Исследование не измеряет новый Bazel speedup;
[старое сравнение](../bazel-comparison/REPORT.md) сохраняет свой отдельный scope.
'''
report=re.sub(r'(?<=[А-Яа-я])(?=\d)',' ',report)
(HERE/'REPORT.md').write_text(report,encoding='utf-8',newline='\n')
adr=f'''# ADR-002: сохранить SQLite как reference после native P03

Статус: локальное исследовательское решение, 2026-12-05. Не production promotion.

Сопоставлены native SQLite WAL/FULL WITHOUT ROWID и RocksDB CF/WAL/sync,
одинаковые canonical payload, pack append+sync-before-index и атомарные metadata
batches. Фактические inventory1M/10M/100M; repeated full lifecycle с update,
cursor, delete, relocation, GC/compaction; 32/96/256MiB, concurrent submitters;
baseline и отдельно forced Bloom/partitioned-filter control.

Full lifecycle SQLite/Rocks ratio составляет {fmt(w['p03']['lifecycle_sqlite_over_rocks'],3)}
на Windows и {fmt(l['p03']['lifecycle_sqlite_over_rocks'],3)} в WSL. Правило пересмотра
при >20% отставании SQLite в полном trace не сработало в пользу RocksDB.
Rocks может выигрывать отдельные batched writes; tuned случайное чтение
существенно ухудшилось. Ни одна из этих отдельных метрик не заменяет lifecycle.

Решение: **retain SQLite reference**, сохранить RocksDB как повторяемый
альтернативный backend. Не объявлять окончательную победу SQLite: 8-byte
catalog keys/48-byte locators не равны production256-bit CAS+bindings,
полная memory ownership, cold/device/power-loss scope не квалифицированы.
Windows≥100k uniform full reads/s не достигнут. Полные данные и неудачные
варианты: [REPORT](REPORT.md), [summary](summary.json), [ACCEPTANCE](ACCEPTANCE.md).

Повторный пересмотр требуется при интегрированной CAS-схеме и реальном workload,
либо при >20% lifecycle regression, превышении memory budget, невозможности
поддерживать заданные publication/recovery/GC semantics. Решение обратимо:
общий pack/transaction contract и независимые correctness oracles сохранены.
'''
(HERE/'ADR-002.md').write_text(adr,encoding='utf-8',newline='\n')
main=ROOT/'research/REPORT.md';old=main.read_text(encoding='utf-8')
if '(g2suite/REPORT.md)' in old.split('\n\n',1)[0]:old=old.split('\n\n',1)[1]
else:old=old.replace('> Новый этап','> Предыдущий этап',1)
prefix='> Новый этап от 2026-12-05: [P03–P05: native storage до 100M, миллионные графы, 40 000 seeded прогонов Windows/WSL, selective chunks, отмена и I/O workers](g2suite/REPORT.md). RFC v0.20; [полная карта приемки](g2suite/ACCEPTANCE.md) и [ADR-002](g2suite/ADR-002.md). Исправлены relocation byte admission и cancellation; отрицательные результаты, повторный strict-serial набор и ограничения сохранены. G2 и M0 остаются открытыми.\n\n'
main.write_text(prefix+old,encoding='utf-8',newline='\n')
print(json.dumps({'report_bytes':len(report.encode()),'audit_checks':s['audit_checks']}))
