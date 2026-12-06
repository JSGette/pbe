> Обновление v0.37: [actual CAS256 scale bridge](../cas-scale/REPORT.md) завершён:1M→100M, RSS growth≤10%, streamable1M chain/fanout/fanin и million closure/GC на Windows/WSL. Windows full-read <100k/s остаётся FAIL; общий G2 открыт. Следующий приоритет — G1/G4 coherence/causal execution; повторять закрытые масштабные серии не требуется.

> Последующий обязательный P03 follow-up: [отчёт](../p03-gate/REPORT.md), RFC v0.35. windows: 105982 full reads/s, 151.12MiB max RSS; wsl: 277593 full reads/s, 147.00MiB max RSS. adopt-pg1-adapter; профиль warmed OS-cache, не полная CAS256/G2 квалификация.

# P03–P05: ведомость доказательств и решений

Это ведомость исследовательской кампании, а не утверждение о прохождении G2.

Новый follow-up: [пакетный source ingress и immutable edits](../capture/REPORT.md), RFC v0.25.
s3 устраняет повторное вычисление CAS ID при проверке ссылок внутри batch,
сохраняя тот же durable commit. Парный контроль в одном бинарнике подтверждает
снижение ID calls и стоимости16-file EditBatch; source head/generation и snapshot
публикуются атомарно в общем arena. Повторены34 numeric и34 action regression
records на каждом хосте (3 Windows action capability exclusions).
Это не новый100M storage/readpath прогон и не закрытие численных G2 gates.
Отрицательный контроль доказывает предел двух live scans; явные CAS edits
не заменяют квалификацию ingress/capabilities и1M→10M namespace.

Предыдущий follow-up: [снимки исходников и реальные действия в общем CAS](../execution/REPORT.md), RFC v0.24.
e3 сохраняет общий каталог/arena и числовой evaluator, добавляя конечный source/action
путь, атомарный action AC и actual-pack read потребителя после relocation.
На хост: 34 case records (Windows: 31 сценарий + 3 ограничения), 34 группы
регрессии c3 и 160 timing samples. Отрицательный e2 контроль удаления
action-definition сохранён, e3 отвергает повреждение. Full scan 1024 файлов
занимает 1,29 с Windows / 4,63 с WSL; capture/seal исключены из action timings
и измерены отдельно. Это не общий phase-free evaluator, не дешёвый incremental
seal и не закрытие численных G2 gates, полного G1/G4 или M0.

Предыдущий follow-up: [общая CAS/AC/evaluator композиция](../composition/REPORT.md), RFC v0.23.
Canonical256-bit IDs, bindings, ordered edges и evaluator разделяют один каталог
и metadata arena; exact-hit bypass доказан authorizer. По35 групп correctness
и5 serial benchmark-блоков на Windows/WSL. Это закрывает минимальный стык
прежних отдельных прототипов, но не100M qualification новой схемы, fairness,
owner-complete ByteBudget, production execution или численные G2 thresholds.

Следующий follow-up: [bounded pack retention / quota](../quota/REPORT.md), RFC v0.22.
Общий logical-file budget, maintenance reserve, writer admission и resumable
relocation проверены при Q16/32/64MiB на Windows/WSL, включая 19+1 групп,
SQLite FULL и process faults. Это отдельный небольшой SQLite/pack adapter;
финальная CAS/AC/scheduler композиция, масштабируемая metadata arena,
физическая квота тома и power-loss по-прежнему не квалифицированы.

Последующее исследование от 2026-12-06: [P04 layout и локальный reader guard](../readpath/REPORT.md).
Отдельный короткий epoch-кандидат улучшил standalone latency и позволил checkpoint
при живом consumer, но задерживает весь GC. Это не переоценка старых timings и
не полный P04/G2 pass; quota/backpressure и pack-backed интеграция остаются открытыми.
Успешное завершение процесса означает совпадение с его оракулом. Численные
пороги, полнота архитектуры и платформенная квалификация проверяются отдельно.
Нормативные требования: [v0.4](../../docs/architecture/sources/RFC-001-v0.4.txt),
разделы P03–P05; изменения владельца сохранены в [RFC](../../docs/architecture/RFC-001.md).
Все значения, включая неудачные варианты, приведены в [отчете](REPORT.md) и
[машинной сводке](summary.json). Порядок воспроизведения: [REPLAY](REPLAY.md).

Основная масштабная серия P05 — `p05-scale-v4-recheck`: полный повтор
117 операций на каждом хосте со строгим последовательным запуском Windows,
затем WSL. Исходная `p05-scale-v4` сохранена как дополнительное свидетельство;
ее межхостовая граница запуска не прошла квалификацию протокола. Подробности
и причина повторения: [протокол](P05-RECHECK-PROTOCOL.md).

| Требование / идея | Доказательство | Решение и граница |
|---|---|---|
| P03: native SQLite WAL/WITHOUT ROWID против RocksDB CF | `scale-v2`, `p03-tune-v6`; одинаковые 4 семейства, pack codec, FULL/sync, pack-before-index | Сохранить SQLite reference. Смена на RocksDB не обоснована полным lifecycle. |
| 1M / 10M / 100M фактических записей | Поэтапная публикация в обе базы, чтение настоящих значений и 100k cursor | Проверено для 8-байтного логического ключа и 48-байтного locator. Не квалифицирует окончательную CAS-схему с 256-битными ID и binding indirection. |
| Uniform, sequential, Zipf .8/1.2 | Baseline uniform/sequential/hot80/hot99; tuned uniform/sequential и дискретный Zipf | Hot80/99 явно не называются Zipf. Все три блока, warmup и настройка RocksDB сохранены. |
| Fanout 1/4/16/128/1000; 1/4/16/64 submitters; 95/5 и 50/50 | Записи wait-таблицы; настоящие producer threads, ограниченная очередь к одному DB actor | Проверено. Это не 64 параллельных DB writer/read connection. |
| Значения 32B…64KiB и чанки 1MiB | Смешанный lifecycle; `p03-boundaries-v9` / `v9b` | Обнаружена и исправлена загрузка oversized relocation batch до проверки бюджета. Исправление проверено на 32/96/256MiB. |
| Ingest/update/open/recovery/delete/relocate/GC/compact | Полные traces, startup/operation/close, RSS/CPU/I/O; interrupted relocation | Проверено для адаптера. Recovery после kill не является power-cut proof. Нет доказательства атомарности каталогов/rename после потери питания. |
| Atomic records/edges/binding | Faults после pack write/sync, до/после DB commit; старое/новое состояние в новом процессе | Ни одной частичной публикации в проверенных точках. |
| Stalled reader и переезд pack | Два независимых reader pin; GC откладывается до закрытия/смерти последнего | Проверено coarse store epoch. Это не per-root pin в окончательной shared CAS-композиции. |
| Quota / ENOSPC / corruption | Предварительная pack quota; corrupt/missing pack; WSL libc ENOSPC после нового pack write+sync | Проверено различимое fail-closed поведение. Quota не включает все DB/WAL/старые packs. Реальное заполнение тома и Windows ENOSPC не квалифицированы. |
| ≥100k full point reads/s, ≥20k mixed node writes/s | Полные значения, checksum и generated-byte oracle; batch1024 для commits | Пороги не подменяются index-only gets или числом транзакций. Windows uniform read порог не достигнут; запись проходит исследованный профиль. |
| Общий memory budget 32/96/256MiB | OS peak RSS + Rust allocator + SQLite/Rocks counters; shared Rocks cache/memtable manager | Наблюдаемые превышения не исключаются. Это не строгая общая ByteBudget, учитывающая каждый C++ allocator/FFI owner. |
| Write amplification ≤5× | Процессные счетчики; отдельный WSL strace с pack/DB/WAL/SST/manifest | Syscall accounting отдельно от latency. Файловые/системные счетчики не доказывают device/NAND amplification и стоимость журналирования ФС. |
| HDD/throttled control и полностью cold P03 | Не квалифицированы этой кампанией | Не объявлены pass. Решение reference допустимо, глобальная квалификация P03 остается открытой. |
| P04: zero semantic/source/child-edge work при exact hit | [Ранее: depth1M + unrelated100M](../g2/REPORT.md), SQL authorizer и source trap | Доказательство reader сохранено; его нельзя переносить на evaluator. |
| P04: выборочное чтение большого значения | `p04-correctness-v4b`, `p04-scale-v4`: 64×1MiB, 0/1/3/64 выбранных чанка | Ровно 1+N чтений записей, N MiB payload, независимый SHA-256; одинаковый root Windows/WSL. SQL authorizer считает обращения к колонкам, а не дисковые страницы. |
| Revocation/context/type/corruption/leases | Новый chunk corpus + предыдущие [native lifetime](../g2/REPORT.md), [pin group](../multipin/REPORT.md) | Выборочная порча не заставляет читать соседний корректный chunk. Revocation закрывает admission; retained binding по-прежнему владеет данными. |
| Cold/warm p95 и restart/open | 5 повторов каждого chunk arm; 10 WSL guest-cold arms, `mincore`=0 до чтения | Windows OS cold и host/VHD/device cold не доказаны. Fresh process не равен cold cache; малое N не устанавливает производственный tail. Порог standalone root не закрыт. |
| P05: typed disk evaluator и RAM control | const/map/branch/join/stream/fail/wait; durable tickets/frames/waits/ready; SQLite-in-memory control | Реальный нерекурсивный evaluator. RAM control использует ту же SQLite схему, не оптимизированный HashMap. Integer stream — агрегат; это не реализация произвольных providers. |
| 1M→100M inventory при фиксированном demand1k/10k | `p05-scale-v4-recheck`, три блока, 1/64 requesters, attach к настоящему inventory | Независимо от reader проверяются ответы, RSS и рост. Все наблюдения входят в сводку. |
| 1M chain/fanin/fanout/stream/hot | Настоящие node definitions, persist-backed continuations/waits, exact executions | Проверено; не экстраполировать на произвольную сборку. |
| 10M bipartite edges / diamonds / cycles2/100k | `p05-fairness-scale-v8`, `p05-scale-v4-recheck` | Пройдено по независимым формулам. 10M dependencies не означает 10M одновременно удерживаемых wait rows. Cycle detection выполняется при quiescence. |
| Random sparse graphs / no lost wakeups | По 10k typed DAG seeds v4 и 10k настоящих async schedules v9 на хост | Малые случайные DAGs и конечные schedules проверены. Большой sparse-random stress и исчерпывающий model checking не заявлены. |
| Реальное wait_io и workers1/4/8/16 | `p05-async-proof-v9`, `p05-async-scale-v9`; bounded job/completion queues, файл, задержка, CPU hash | Проверено отдельно от прежнего WAIT-барьера подписчиков. Metadata actor один; это не параллельные транзакции. |
| Duplicate/stale wakeup, single-flight и shared consumer | Каждое успешное I/O completion повторяется; generation/state guard, 64 subscriber, detach original, million hot I/O | Проверяются точные producer counts и отсутствие повторного выполнения. |
| Отмена последнего подписчика ≤1s | v4 counterexample → v5 stop-admission → v7 durable epoch fence, отдельный reap; v9 regression | Eager cleanup отклонен как граница отмены. Epoch fence перспективен, но 5 повторов не квалифицируют production p99; физический reclaim и file vacuum учитываются отдельно. |
| Fairness: ten tiny requests | FIFO и reservation1/8 событий, isolated baseline, 5 блоков на million chain/hot | Диагностика, не доказательство одинаковой доли CPU: цена событий неоднородна. Производственная политика требует временной/байтовой квоты и композиции. |
| 64/128/256/512MiB и 1/2/4/16/64 requesters | Window sweep + actual worker sweep, OS peak RSS и allocator counters | Наблюдаемые пределы проверены; owner-complete allocation admission не доказан. |
| Oversized atomic / streamable aggregate | 1MiB atomic success; 128MiB под64MiB → ResourceExhausted до payload allocation; million stream | Проверено фиксированное reservation правило. Это не полная система decoded-byte leasing. |
| Quota/backpressure/recovery composition | Worker queues bounded; store quota/error cases независимы | Scheduler-wide disk quota/backpressure, restart in-flight I/O, multi-epoch fairness и shared CAS/AC интеграция остаются отдельными требованиями. |

Итоговое решение: результаты достаточны для сохранения SQLite reference,
отказа от eager cancellation sweep как условия пользовательской отмены и
продолжения epoch-fenced evaluator. **G2 — не pass; M0 — не закрыт.**
Нативные Mac/ARM отложены владельцем; они не являются отрицательными или
положительными результатами Windows/WSL. Общий 24-часовой soak и G0 review
относятся к композиции M0 и здесь не подменяются короткими синтетическими runs.
