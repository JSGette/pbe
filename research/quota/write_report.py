"""Render the audited findings, including costs, negative controls and limits."""
import json
from pathlib import Path
HERE=Path(__file__).parent;s=json.loads((HERE/'summary.json').read_text(encoding='utf-8'));hosts=s['hosts']
def f(v):return f'{v:.4f}'
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,row))+' |' for row in rows])
metrics=[];peaks=[];cancels=[]
for host,h in hosts.items():
    for q,peak in h['primary_sampled_peaks'].items():peaks.append([host,q,f(peak/(1<<20)),peak])
    for m in h['metrics']:
        if m['category']=='cancel-reservation':cancels.append([host,m['quota_mib'],m['roundtrip_ms']['n'],f(m['roundtrip_ms']['p50']),f(m['roundtrip_ms']['p95'])]);continue
        metrics.append([host,m['quota_mib'],m['category'],m['native_ms']['n'],f(m['native_ms']['p50']),f(m['native_ms']['p95']),f(m['process_ms']['p50']),f(m['cpu_ms']['p50']),f(m['peak_rss_mib'])])
text=f'''# Квоты pack-backed CAS: admission, удержание и восстановление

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
{hosts['windows']['checkpoint_reject_ms']:.3f} / {hosts['wsl']['checkpoint_reject_ms']:.3f} мс Windows/WSL.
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

{table(['Хост','Q MiB','Peak MiB','Peak bytes'],peaks)}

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

{table(['Хост','Q MiB','Операция','N','Native p50 ms','Native p95 ms','Process p50 ms','CPU p50 ms','Peak RSS MiB'],metrics)}

Windows CPU имеет дискретность примерно 15,625ms: ноль не означает отсутствие
работы. RSS включает процесс и библиотечный overhead; это не доказательство
owner-complete ByteBudget. Полные p95/max process/CPU и отдельные samples —
в [summary.json](summary.json) и архивах.

Отмена уже выданного, но ещё не записанного резерва: wall roundtrip команды,
ответа и завершения процесса, включая journal/JSON overhead harness;
время первоначального admission сюда не входит.

{table(['Хост','Q MiB','N','Cancel p50 ms','Cancel p95/max ms'],cancels)}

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
Аудит выполнил **{s['audit_checks']:,} проверок**, сверил
**{sum(h['process_receipts'] for h in hosts.values()):,} ACK process receipts** всех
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
'''
(HERE/'REPORT.md').write_text(text,encoding='utf-8',newline='\n')
print(json.dumps(dict(report_bytes=len(text.encode()),audit_checks=s['audit_checks'],native_q32={h:{m['category']:m.get('native_ms',m.get('roundtrip_ms')) for m in v['metrics'] if m['quota_mib']==32} for h,v in hosts.items()})))
