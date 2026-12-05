# P03–P05: native storage, selective reader и дисковый evaluator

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
Отдельный Python audit выполнил **1,473,897 проверок** и сверил
**45,058 native process receipts**.
Разделение по хостам: 22,546 / 22,512.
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
имел перекрытие 2,78s, хотя native UTC показывал разрыв. Поэтому весь 117-row
набор повторен с fresh fixtures на каждом хосте, строго после завершения
предыдущей обертки; основной анализ использует `p05-scale-v4-recheck`.
Старые 234 rows и первоначальные архивы сохранены, новый набор выбран по
критерию протокола, а не по лучшим timings.
Audit сохраняет 2 обратных UTC-шагов;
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

| Хост | Backend | v2 reads/s | v6 reads/s | mixed nodes/s | lifecycle s | v6 uniform RSS MiB |
|---|---|---|---|---|---|---|
| windows | sqlite | 74 469 | 76 531 | 373 681 | 3.02 | 150.40 |
| windows | rocks | 16 965 | 5 191 | 474 042 | 3.04 | 167.98 |
| wsl | sqlite | 197 684 | 191 736 | 235 497 | 2.64 | 146.50 |
| wsl | rocks | 64 125 | 11 679 | 259 125 | 2.82 | 159.96 |


SQLite/Rocks lifecycle ratio: Windows **0.993**,
WSL **0.936**. Это не обосновывает смену
reference backend по правилу >20% в пользу RocksDB. См. [ADR-002](ADR-002.md).
Windows full uniform read не достиг ≥100k/s; WSL SQLite достиг его в этом
профиле. Mixed writes превышают ≥20k nodes/s. Падение tuned RocksDB сохранено:
неудачная настройка не замещает baseline и не доказывает, что RocksDB вообще медленный.
Причина регрессии partitioned/Bloom-конфигурации отдельно не установлена.

Количество RSS observations выше заданного профиля в baseline+tuned:
Windows **0**, WSL **0**.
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
64MiB payload, затем проверял атомарный batch. При профиле 32MiB RSS достиг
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

| Backend | Компонент | Записано MiB |
|---|---|---|
| sqlite | other_metadata | 0.00 |
| sqlite | sqlite_db | 23.31 |
| sqlite | sqlite_wal | 31.20 |
| sqlite | pack | 189.67 |
| rocks | other_metadata | 0.71 |
| rocks | rocks_manifest | 0.00 |
| rocks | pack | 189.67 |
| rocks | rocks_wal | 14.84 |
| rocks | rocks_sst | 21.55 |


Суммарные syscall writes / canonical key+payload двух ingestions:
SQLite **1.59×**,
RocksDB **1.48×**.
Это ниже 5× на данном trace, но не квалифицирует block-device/NAND write
amplification, журналы ФС, иные shape или Windows parity. Stored file size
не использовался как замена накопленных writes.

## P04: большие values и выборочное потребление

Использован байтово неизменный original Store, отдельно от P03 adapter.
Root содержит manifest64×1MiB. На обоих хостах root
`538c7bf19c799eb7079ae2406e9e32a6b7785369873202d3576b38a214596e12` одинаков. Для 0/1/3/64 chunks получено ровно 1+N
record reads и NMiB payload; Python проверяет независимый combined SHA-256.
Проверены wrong context, invalid index с освобождением lease, порча выбранного
chunk, доступ к другому правильному chunk, repair/revocation/retained binding/GC.

| Хост | Режим | N | root p95 ms | операция median ms | RSS MiB |
|---|---|---|---|---|---|
| windows | cache_uncontrolled_0_chunks | 5 | 7.81 | 8.10 | 14.99 |
| windows | cache_uncontrolled_1_chunks | 5 | 7.91 | 12.91 | 16.06 |
| windows | cache_uncontrolled_3_chunks | 5 | 8.63 | 23.54 | 16.07 |
| windows | cache_uncontrolled_64_chunks | 5 | 7.93 | 335.33 | 16.59 |
| wsl | cache_uncontrolled_0_chunks | 5 | 5.59 | 6.68 | 19.32 |
| wsl | cache_uncontrolled_1_chunks | 5 | 6.03 | 8.98 | 21.32 |
| wsl | cache_uncontrolled_3_chunks | 5 | 5.48 | 12.85 | 21.32 |
| wsl | cache_uncontrolled_64_chunks | 5 | 5.86 | 136.63 | 21.33 |
| wsl | guest_cold_0_chunks | 5 | 13.82 | 14.39 | 19.32 |
| wsl | guest_cold_1_chunks | 5 | 14.23 | 22.05 | 21.32 |


`cache_uncontrolled` означает fresh native process без принудительного удаления
file cache; эти пять наблюдений нельзя переименовать в гарантированный warm
или cold режим. `guest_cold`: до каждого вызова WSL checkpoint/fsync/fadvise,
`mincore` подтвердил 0 resident pages; квалифицированы **10/10**.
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

| Хост | Demand–requesters | RSS1M MiB | RSS100M MiB | Рост |
|---|---|---|---|---|
| windows | 1000-1 | 8.76 | 8.77 | 0.04% |
| windows | 1000-64 | 8.78 | 8.79 | 0.09% |
| windows | 10000-1 | 9.30 | 9.29 | -0.13% |
| windows | 10000-64 | 9.30 | 9.30 | 0.00% |
| wsl | 1000-1 | 13.00 | 13.25 | 1.92% |
| wsl | 1000-64 | 13.25 | 13.25 | 0.00% |
| wsl | 10000-1 | 13.75 | 13.50 | -1.82% |
| wsl | 10000-64 | 13.50 | 13.50 | 0.00% |


Inventory здесь действительно содержит до 100M definitions; demanded subgraph
остается 1k/10k. Значения — медианы трех повторов; критерий роста RSS ≤10%
проверяется по каждой строке, а не по усреднению разных demand sizes.

| Хост | Граф 1M | Время s | RSS MiB | Выполнений | Max waits |
|---|---|---|---|---|---|
| windows | million-chain | 12.54 | 74.71 | 1000000 | 999999 |
| windows | million-fanin | 12.14 | 44.86 | 1000001 | 2 |
| windows | million-fanout | 12.05 | 44.88 | 1000001 | 2 |
| windows | million-stream | 12.05 | 44.96 | 1000001 | 2 |
| windows | million-hot | 19.95 | 110.60 | 1000002 | 2000000 |
| wsl | million-chain | 13.80 | 81.00 | 1000000 | 999999 |
| wsl | million-fanin | 13.67 | 47.00 | 1000001 | 2 |
| wsl | million-fanout | 13.51 | 46.75 | 1000001 | 2 |
| wsl | million-stream | 14.19 | 47.00 | 1000001 | 2 |
| wsl | million-hot | 21.67 | 107.75 | 1000002 | 2000000 |


10M inner bipartite edges плюс 10k root edges и 100k diamonds проверены отдельным
closed-form oracle, включая exact producer executions; результаты в summary.
Это число dependency requests, не 10M одновременно живых wait rows.
Циклы 2/100k и missing/fail заканчиваются ошибкой с очисткой ожиданий.
Выявление cycles при quiescence не является универсальным online cycle witness.

### Отмена: найденный дефект и два разных вида завершения

v4 после последнего detach продолжал создавать demand по цепочке: cancellation
drain **9 300.51ms Windows / 10 146.27ms WSL**.
v5 остановил admission/execution, но физический проход по 1,9M waits остается
медленным (все пять повторов сохранены). Поэтому sweep отклонен как граница
пользовательской отмены. v7 атомарно закрывает epoch и увеличивает generation;
новые/запоздалые ответы старого поколения не принимаются даже после reopen.
Наличие другого subscriber сохраняет общую работу.

| Хост | Сценарий | Fence median ms | Fence max ms | Оставлено rows | Reap max ms |
|---|---|---|---|---|---|
| windows | chain-100000 | 0.571 | 0.635 | 100000 | 4.728 |
| windows | hot-100000 | 0.612 | 0.630 | 99999 | 4.161 |
| windows | hot-1900000 | 0.651 | 0.673 | 1899999 | 44.846 |
| wsl | chain-100000 | 1.267 | 1.306 | 100000 | 6.137 |
| wsl | hot-100000 | 1.388 | 1.531 | 99999 | 5.319 |
| wsl | hot-1900000 | 1.373 | 1.502 | 1899999 | 23.555 |


Fence включает durable transaction и отключение всех 64 root subscribers.
Raw old-generation rows остаются на диске и показаны отдельно; затем отдельный
reap очищает таблицы и делает checkpoint. File vacuum/возврат места ОС не измерен.
Пять повторов не устанавливают production p99. v9 повторно проверяет generation
и unresolved state для success/error/duplicate I/O completions.

### Fairness и workers

Десять tiny const jobs добавлены к million chain/hot graph. Baseline isolated
p95 умножается на 8 для заданной 1/8 event share. Ниже диапазон batch p95 по
пяти блокам и худшее нормированное отношение; raw latencies не отбрасывались.

| Хост | Граф–policy | Batch p95 ms | Max normalized ratio | Все ≤2× |
|---|---|---|---|---|
| windows | chain-fifo | 1.88–1.92 | 0.31 | True |
| windows | chain-reserved | 1.93–2.02 | 0.31 | True |
| windows | hot-fifo | 4.04–4.09 | 0.66 | True |
| windows | hot-reserved | 4.34–4.50 | 0.71 | True |
| wsl | chain-fifo | 2.50–2.86 | 0.29 | True |
| wsl | chain-reserved | 2.50–3.44 | 0.31 | True |
| wsl | hot-fifo | 4.25–4.59 | 0.48 | True |
| wsl | hot-reserved | 4.63–5.32 | 0.51 | True |


Event share не равен CPU-time share: цена шага неоднородна, результат доступен
после commit. Поэтому даже успешное число — диагностический результат,
а не квалификация production scheduler fairness. FIFO и reserved сохранены
вместе с полным временем фонового графа.

В v9 реальные workers читают файл 32B, проверяют bytes, ждут 2ms и выполняют 1000
SHA-256 iterations. Очереди pending/completed имеют capacity2W каждая, active≤W.
Metadata actor остается один. 256 независимых I/O producers /64 requesters,
три блока; профиль–workers в первой колонке. Million shared I/O дополнительно
проверяет ровно одно I/O execution при 1M parents.

| Хост | MiB–workers | Median ms | RSS MiB | Peak workers | RSS≤cap |
|---|---|---|---|---|---|
| windows | 64-1 | 814.84 | 8.73 | 1 | True |
| windows | 64-4 | 201.92 | 8.82 | 4 | True |
| windows | 64-8 | 110.74 | 8.96 | 8 | True |
| windows | 64-16 | 61.23 | 9.16 | 16 | True |
| windows | 128-1 | 811.66 | 8.74 | 1 | True |
| windows | 128-4 | 201.82 | 8.82 | 4 | True |
| windows | 128-8 | 106.72 | 8.92 | 8 | True |
| windows | 128-16 | 62.04 | 9.16 | 16 | True |
| windows | 256-1 | 814.38 | 8.73 | 1 | True |
| windows | 256-4 | 201.38 | 8.82 | 4 | True |
| windows | 256-8 | 105.98 | 8.93 | 8 | True |
| windows | 256-16 | 60.14 | 9.12 | 16 | True |
| windows | 512-1 | 815.58 | 8.72 | 1 | True |
| windows | 512-4 | 209.66 | 8.82 | 4 | True |
| windows | 512-8 | 105.34 | 8.88 | 8 | True |
| windows | 512-16 | 59.68 | 9.15 | 16 | True |
| wsl | 64-1 | 550.28 | 13.00 | 1 | True |
| wsl | 64-4 | 138.98 | 13.25 | 4 | True |
| wsl | 64-8 | 71.16 | 13.50 | 8 | True |
| wsl | 64-16 | 37.34 | 13.25 | 16 | True |
| wsl | 128-1 | 553.33 | 13.25 | 1 | True |
| wsl | 128-4 | 139.90 | 13.25 | 4 | True |
| wsl | 128-8 | 71.13 | 13.25 | 8 | True |
| wsl | 128-16 | 37.21 | 13.25 | 16 | True |
| wsl | 256-1 | 551.96 | 13.25 | 1 | True |
| wsl | 256-4 | 140.41 | 13.25 | 4 | True |
| wsl | 256-8 | 71.61 | 13.50 | 8 | True |
| wsl | 256-16 | 37.07 | 13.25 | 16 | True |
| wsl | 512-1 | 554.06 | 13.25 | 1 | True |
| wsl | 512-4 | 140.67 | 13.50 | 4 | True |
| wsl | 512-8 | 72.10 | 13.50 | 8 | True |
| wsl | 512-16 | 37.38 | 13.25 | 16 | True |


При атомарном значении 1MiB получен правильный результат; запрос 128MiB под
профилем 64MiB возвращает ResourceExhausted до payload allocation. Это фиксированная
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
- v6 relocation нарушал 32MiB профиль на 1MiB chunks; v9 исправляет pre-read admission.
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
