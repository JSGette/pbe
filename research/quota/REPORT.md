# Квоты pack-backed CAS: admission, удержание и восстановление

Продолжение [P04 reader lifetime](../readpath/REPORT.md), RFC v0.22.
Windows x86_64 и Linux x86_64 в WSL, SSD E:, Rust O3/fat LTO/native CPU.
Mac/ARM отложены владельцем. Все команды и исправления есть в
[журнале](../activity/actions.jsonl).

## Результат и решение

Реализован и проверен отдельный SQLite/pack-кандидат с общим учётом pack-файлов,
резервом метаданных и места для relocation, сериализацией писателей и
восстановлением неподтверждённого хвоста. **19 групп correctness + одна точная
граница на каждом хосте прошли**. Основные серии: 230 ACK-вызовов correctness
и 340 benchmark-вызовов на хост, плюс отдельные интерактивные процессы,
конкурирующие писатели и legacy control. Пять последовательных timing-блоков
на каждый размер квоты.

Общий лимит остановил рост данных при живых читателях. После close/death
последнего читателя GC освободил старые packs, запись продолжилась. Отмена
резерва и смерть его владельца не оставили занятую квоту. Прерванное relocation
продолжилось без повторного копирования уже опубликованных записей.

Это завершение данного ограниченного эксперимента, **не полный G2/M0 pass**.
Кандидат резервирует значительную долю пространства, использует маленькую
метадатную арену и не реализует окончательный shared CAS/AC/scheduler.

## Что ограничивает квота

Q — сумма логических длин принадлежащих кешу обычных файлов с зарезервированной
ёмкостью метаданных. Она не включает физическую аллокацию кластеров, inode/MFT,
журнал ФС, VHDX, свободное место всего тома или NAND write amplification.
Это не обещание защиты от внешнего процесса, заполнившего диск.

| Q, MiB | Metadata reserve M | Normal pack ceiling P=(Q−M)/2 | Maintenance pack ceiling 2P |
|---|---|---|---|
| 16 | 8 | 4 | 8 |
| 32 | 8 | 12 | 24 |
| 64 | 8 | 28 | 56 |

При admission учитываются **все** существующие packs: активные, старые,
неиспользуемые и хвосты после сбоя. Проверка и запись принадлежат одному
межпроцессному writer lock. Обычная запись не расходует maintenance reserve.
Если total_pack_bytes + requested_bytes > P, возвращается Backpressure до
генерации payload. Relocation заранее проверяет место для всех ещё живых байтов
и ограничивает отдельные batches 2MiB при memory profile 32MiB.

M=8MiB — консервативный envelope для данного SQLite-профиля: DB максимум
512×4096=2MiB, spill отключён, успешный TRUNCATE checkpoint перед каждой
транзакцией, нет SQL snapshot на время consumer. WAL/SHM/DB/config/locks
учитываются отдельно. Эти PRAGMA имеют разные роли:
[max_page_count](https://www.sqlite.org/pragma.html#pragma_max_page_count)
ограничивает DB; [cache_spill](https://www.sqlite.org/pragma.html#pragma_cache_spill)
управляет промежуточным сбросом грязных страниц;
[TRUNCATE checkpoint](https://www.sqlite.org/pragma.html#pragma_wal_checkpoint)
при успехе обнуляет WAL. Сам по себе max_page_count не является WAL-квотой.
Проверяются возвращаемые page count, WAL mode и отключение spill.

При занятом checkpoint timeout=0 даёт отказ до pack append. В отдельном
snapshot-контроле полный процесс отказа занял
8.684 / 4.307 мс Windows/WSL.
Snapshot после теста закрыт; повторная запись прошла. Это контролируемый
отрицательный случай, а не поддержка произвольных долгих внешних SQL readers.

## Lifetime и recovery

Переиспользован неизменный P03 Store v9: checksum, публикация синхронизированных
pack bytes до атомарного индекса, coarse shared GC lock и bounded relocation
window. Расширение подключено через include в тот же Rust module; старый
storage.rs сохранён байт-в-байт до этой строки. SQLite reference сохранён,
RocksDB в новом квотном адаптере не квалифицировался.

Читатель запоминает locator под shared GC lock и не держит SQL transaction.
Даже после удаления ключа и перемещения других записей его старые байты
остаются доступны. GC требует exclusive lock, поэтому освобождение старых
packs откладывается до последнего close/death.

В той же транзакции, что и locators, сохраняется монотонная граница
подтверждённых байтов активного pack. При restart exclusive writer обрезает
только хвост за этой границей. Удаление ключа не уменьшает watermark —
подтверждённые байты, ещё доступные старым читателям, не становятся хвостом.
Для Windows нужен отдельный write handle: append-only handle не разрешил
SetEndOfFile в первом варианте.

Начало relocation атомарно публикует active generation, marker и нулевой
watermark нового pack. Пока marker существует, обычные публикации получают
Backpressure. Resume пропускает locators, уже принадлежащие целевому pack;
после завершения marker удаляется. Учитываются старые и новые packs до GC.
Отмена здесь означает освобождение ещё не записанного резерва/прекращение
bounded steps; это не реализация cancellation всего scheduler.

## Проверки и отрицательные результаты

- Q16/32/64: заполнение normal allowance, два reader-процесса, удаление половины
  индекса, relocation, повторные отказы, один close, один kill, GC и новая запись.
- Пять точек остановки публикации: после admission, pack write, pack sync,
  до index commit и после commit. Старое/новое состояние различается правильно;
  неподтверждённый хвост 1MiB удаляется, подтверждённый сохраняется.
- Остановка после начала relocation и после первого batch; четыре дополнительные
  остановки при продолжении уже начатого relocation. Хвост до 2MiB удаляется;
  число повторно нужных записей соответствует оставшейся работе.
- Пять cancel-reservation и смерть владельца резерва; конкурентный писатель
  получает writer-busy, затем может продолжить. Отдельные восемь настоящих
  producer-процессов в волнах заполняют ровно четыре слота по 1MiB при Q16.
- SQLite FULL: сначала fills waits, затем реальные records/pack batches.
  Неуспешная индексная транзакция не публикует 128 записей; recovery удаляет
  4096 неподтверждённых pack bytes. Каталог проверен Python независимо по байтам
  и SHA-256, старый reader остаётся корректным.
- Точная maintenance-граница: при Q16 накоплено 8MiB packs; завершение paused
  relocation не копирует записи заново. Следующая попытка отклонена, набор
  pack-файлов не изменился. После смерти reader удалено 6MiB старых packs.
- **Legacy negative control:** квота активного pack 8MiB не помешала трём
  relocation накопить 32MiB packs при живом reader. Это больше гипотетического
  общего Q24, ещё до учёта SQLite. Контроль подтверждает необходимость общего
  учёта, но не является сравнением одинаковых throughput-политик.

Наблюдаемые пики logical file length в основной correctness-серии вместе с
точной boundary-проверкой:

| Хост | Q MiB | Peak MiB | Peak bytes |
|---|---|---|---|
| windows | 16 | 8.0587 | 8450185 |
| windows | 32 | 18.0548 | 18931825 |
| windows | 64 | 42.0548 | 44097649 |
| wsl | 16 | 8.0587 | 8450185 |
| wsl | 32 | 18.0587 | 18935945 |
| wsl | 64 | 42.0587 | 44101769 |

В correctness использовались native inventories и внешний polling каждые 1ms;
polling может пропустить короткий промежуточный пик. Граница admission проверена
кодом и точными граничными сценариями, но это не исчерпывающий VFS-level proof
произвольной версии SQLite или физического расхода ФС. Архивы сохраняют
отдельно DB/WAL/SHM/pack размеры и наблюдения, а не только общий максимум.

## Производительность и память

Пять блоков на Q, порядок Q чередуется. Сначала полностью Windows, затем WSL;
host timestamps подтверждены audit. Polling файлов отключён во время timings.
Каждый вызов — свежий процесс с неквалифицированным состоянием OS cache;
**cold cache не заявлен**. Native time включает open/config/recovery, действие,
checksums/генерацию проверочных байтов и внутренние inventories. Process wall
дополнительно включает запуск, JSON/ACK observer и завершение. Это не времена
чистого SSD I/O и не прошлый P04 exact root acquire.

`put-1mib` публикует один chunk; `relocate-half` переносит 2/6/14MiB при
Q16/32/64, `gc-reclaim` удаляет старый pack 4/12/28MiB. `read-1mib` включает
проверку сгенерированных байтов и hash. При N=5 эмпирический p95 равен максимуму;
производственный tail и новый speedup относительно Bazel не измерялись.

| Хост | Q MiB | Операция | N | Native p50 ms | Native p95 ms | Process p50 ms | CPU p50 ms | Peak RSS MiB |
|---|---|---|---|---|---|---|---|---|
| windows | 16 | gc-deferred | 5 | 0.6558 | 0.7037 | 6.7266 | 0.0000 | 7.5430 |
| windows | 16 | gc-reclaim | 5 | 1.6639 | 1.7451 | 6.8419 | 0.0000 | 7.5430 |
| windows | 16 | put-1mib | 20 | 4.8872 | 5.3370 | 11.7058 | 0.0000 | 9.6562 |
| windows | 16 | read-1mib | 5 | 2.3485 | 2.3526 | 8.5180 | 0.0000 | 9.5195 |
| windows | 16 | reject-quota | 5 | 0.6855 | 0.7404 | 6.4831 | 0.0000 | 7.5352 |
| windows | 16 | relocate-half | 5 | 7.5889 | 7.9381 | 14.2372 | 15.6250 | 11.7031 |
| windows | 32 | gc-deferred | 5 | 0.6400 | 0.6733 | 6.8989 | 0.0000 | 7.5430 |
| windows | 32 | gc-reclaim | 5 | 2.2065 | 2.2425 | 7.5422 | 15.6250 | 7.5391 |
| windows | 32 | put-1mib | 60 | 4.9087 | 5.4482 | 11.7099 | 0.0000 | 9.6602 |
| windows | 32 | read-1mib | 5 | 2.3030 | 2.3686 | 8.4708 | 0.0000 | 9.5000 |
| windows | 32 | reject-quota | 5 | 0.6901 | 0.7511 | 6.5172 | 0.0000 | 7.5430 |
| windows | 32 | relocate-half | 5 | 17.1842 | 17.4966 | 23.3834 | 15.6250 | 11.7031 |
| windows | 64 | gc-deferred | 5 | 0.6489 | 0.6642 | 6.9132 | 0.0000 | 7.5352 |
| windows | 64 | gc-reclaim | 5 | 3.2134 | 3.3472 | 8.5351 | 15.6250 | 7.5391 |
| windows | 64 | put-1mib | 140 | 4.9394 | 5.5082 | 11.7699 | 0.0000 | 9.6562 |
| windows | 64 | read-1mib | 5 | 2.3000 | 2.3932 | 8.2786 | 0.0000 | 9.5039 |
| windows | 64 | reject-quota | 5 | 0.7170 | 0.8144 | 6.6202 | 15.6250 | 7.5430 |
| windows | 64 | relocate-half | 5 | 34.1699 | 34.6108 | 40.9667 | 31.2500 | 11.7227 |
| wsl | 16 | gc-deferred | 5 | 0.5870 | 0.6070 | 2.9757 | 1.5680 | 13.5000 |
| wsl | 16 | gc-reclaim | 5 | 0.7932 | 0.8233 | 3.3462 | 2.1350 | 13.5000 |
| wsl | 16 | put-1mib | 20 | 7.3384 | 8.0254 | 9.8572 | 4.0695 | 15.5000 |
| wsl | 16 | read-1mib | 5 | 2.2201 | 2.2315 | 4.6276 | 3.3320 | 15.5000 |
| wsl | 16 | reject-quota | 5 | 0.6238 | 0.6636 | 3.1433 | 1.6830 | 13.5000 |
| wsl | 16 | relocate-half | 5 | 16.5352 | 18.8669 | 19.0301 | 5.4950 | 17.5000 |
| wsl | 32 | gc-deferred | 5 | 0.5863 | 0.6468 | 3.1283 | 1.6600 | 13.2500 |
| wsl | 32 | gc-reclaim | 5 | 1.2846 | 1.3301 | 3.7832 | 2.6010 | 13.5000 |
| wsl | 32 | put-1mib | 60 | 7.4621 | 8.2446 | 10.0224 | 4.1715 | 15.5000 |
| wsl | 32 | read-1mib | 5 | 2.2620 | 2.3794 | 4.7433 | 3.4590 | 15.5000 |
| wsl | 32 | reject-quota | 5 | 0.6259 | 0.6764 | 3.3497 | 1.8560 | 13.5000 |
| wsl | 32 | relocate-half | 5 | 35.8041 | 36.4038 | 38.2677 | 14.8130 | 18.3555 |
| wsl | 64 | gc-deferred | 5 | 0.5886 | 0.6333 | 3.1851 | 1.7550 | 13.5000 |
| wsl | 64 | gc-reclaim | 5 | 2.3394 | 2.4889 | 4.9479 | 3.6850 | 13.5000 |
| wsl | 64 | put-1mib | 140 | 7.4502 | 8.4130 | 9.9944 | 4.1485 | 15.5000 |
| wsl | 64 | read-1mib | 5 | 2.2645 | 2.3627 | 4.7917 | 3.3600 | 15.5000 |
| wsl | 64 | reject-quota | 5 | 0.6167 | 0.6541 | 3.4048 | 2.0200 | 13.2500 |
| wsl | 64 | relocate-half | 5 | 66.1556 | 67.0906 | 68.7461 | 27.4960 | 18.3555 |

Windows CPU имеет дискретность примерно 15,625ms: ноль не означает отсутствие
работы. RSS включает процесс и библиотечный overhead; это не доказательство
owner-complete ByteBudget. Полные p95/max process/CPU и отдельные samples —
в [summary.json](summary.json) и архивах.

Отмена уже выданного, но ещё не записанного резерва: wall roundtrip команды,
ответа и завершения процесса, включая journal/JSON overhead harness;
время первоначального admission сюда не входит.

| Хост | Q MiB | N | Cancel p50 ms | Cancel p95/max ms |
|---|---|---|---|---|
| windows | 16 | 5 | 2.2007 | 2.2623 |
| windows | 32 | 5 | 2.1463 | 2.4332 |
| windows | 64 | 5 | 2.1380 | 2.2199 |
| wsl | 16 | 5 | 3.4077 | 3.9032 |
| wsl | 32 | 5 | 3.3865 | 3.6374 |
| wsl | 64 | 5 | 3.2449 | 3.2628 |

## История и воспроизведение

q1 не собрался из-за попытки прочитать SQL integer как u64; исправлены только
типы PRAGMA результатов. q2 воспроизвёл Windows AccessDenied при trim. В WSL
q2 выявил неверное ожидание harness: FULL таблицы waits не исключает вставку
в records. q3 исправил handle и проверял реальный index FULL; его 14 групп
прошли на обоих хостах. q4 добавил немедленный checkpoint backpressure и
проверки resume faults; нативный код после этих измерений не менялся.
Отрицательные попытки, исходники, Cargo.lock, compiler output и hashes сохранены.

[Протокол](PROTOCOL.md), [replay](REPLAY.md), [audit](audit.py).
Основные архивы: [Windows](evidence/windows.zip), [WSL](evidence/wsl.zip).
Отдельный поздний boundary supplement: [Windows](evidence/windows-boundary.zip),
[WSL](evidence/wsl-boundary.zip). Точный состав задают соседние manifests;
общая scope-строка collector описывает кампанию, supplement содержит только
boundary receipts/harness и baseline source identity.
Аудит выполнил **40,879 проверок**, сверил
**1,696 ACK process receipts** всех
версий, интерактивные/конкурентные процессы, raw stdout, file sums, независимые
payload hashes, исходники и последовательность timing-хостов.

## Что остаётся открытым

Промежуточный адаптер использует 64-bit synthetic keys и P03 locators, а не
окончательную 256-bit CAS identity/binding схему. Это проверка композиции pack
lifetime, quotas и relocation, не перенос всех P04 exact-hit гарантий на CAS.
Нет общей scheduler admission/fairness, автоматической eviction policy,
полного recovery in-flight I/O или shared CAS/AC ownership. Пока все данные
живы, backpressure может сохраняться сколько угодно: квота ограничивает рост,
но не обещает прогресс без освобождения данных/читателей.

Fixed 2MiB metadata arena не масштабируется на 100M ключей; её производственный
размер, общая memory accounting и менее расточительный maintenance reserve
требуют отдельной проверки. Все destructive actors должны соблюдать один gate
и writer protocol. Legacy clients, aliases/hardlinks, network FS и внешние
SQL writers не входят в квалификацию. Kill/restart не доказывает power-loss
durability каталогов и rename. Нативные Mac/ARM, device-cold и полный M0 soak
по-прежнему открыты или отложены.

Для RFC: общий учёт старых packs и metadata/WAL обязателен; место для reclaim
резервируется до normal admission; recovery не должно повторно расходовать
весь copy reserve. CAS и локальный AC остаются включёнными по умолчанию,
source snapshots — через CAS, product output base не добавлен.
