> Новый этап: [CAS256 до100M и миллионные графы](cas-scale/REPORT.md), RFC v0.37. windows: max RSS growth 0.175%, 100M full reads min 93733/s (FAIL against100k/s); wsl: max RSS growth 1.852%, 100M full reads min 234069/s (PASS against100k/s). Ограниченный P05 scale bridge завершён; полный G2/G0 открыт.

> Новый этап: [общий бюджет CAS/AC/evaluator](budget/REPORT.md), RFC v0.36. b4: 10k интегрированных schedules на ОС, четыре RAM-профиля, same-process failure/retry, 320 итоговых измерений. Квалифицирован конечный admission; полный G2/G0 открыт.

> Новый этап: [P03 full-read gate и закрытие M0](p03-gate/REPORT.md), RFC v0.35. windows: 105982 full reads/s, 151.12MiB max RSS; wsl: 277593 full reads/s, 147.00MiB max RSS. Решение: adopt-pg1-adapter. Namespace tuning отложен; G3 generalized reuse имеет явное DEFER. Полные G2/G0 открыты.

> Новый этап: [проверка каноничности при декодировании namespace](namespace-lookup/REPORT.md), RFC v0.34. 1200 основных замеров Windows/WSL, 170 новых qualification cases и 60 полных аудитов. Решение: adopt-local-canonical-decoder. M0 открыт.

> Предыдущий этап: [широкое сравнение форматов namespace](namespace-format/REPORT.md), RFC v0.33. 800 замеров Windows/WSL до 10M записей и 88 полных аудитов. Решение: retain-n6a-default-n11a-qualified-candidate. Полные G1/G2/M0 открыты.

> Предыдущий этап: [проверка общих компонентов пути](namespace-prefix/REPORT.md), RFC v0.32. 640 замеров и полный набор correctness на Windows/WSL. windows: deep-edit p95 45.982 ms (<=25 ms: False); wsl: deep-edit p95 15.064 ms (<=25 ms: True). Полные G1/G2/M0 открыты.

> Предыдущий этап: [профилирование namespace и проверка имён без аллокаций](namespace-decode/REPORT.md), RFC v0.31. 680 замеров Windows/WSL, нативная проверка эквивалентности и тот же формат CAS. Полные G1/G2/M0 открыты.

> Предыдущий этап: [страницы blob-ссылок namespace](namespace-refs/REPORT.md), RFC v0.30. Завершены 1020 замеров, 464 qualification records и 132 полных аудита Windows/WSL. Устранена цепочка из-за 64 direct refs; сохранены отрицательные результаты чтения, полный учёт памяти и 25 мс gate. Полный G1/G2/M0 открыт.

> Предыдущий этап: [ограниченный WAL и частота checkpoint](checkpoint/REPORT.md), RFC v0.29. Завершены 530 замеров, 336 qualification records и 28 полных аудитов Windows/WSL. Сохранены формат/CAS-ID, FULL и atomic heads; измерены выигрыш времени и рост WAL. Глубокие каталоги и полный G1/G2/M0 остаются открытыми.

> Предыдущий этап: [форматы namespace и хвосты задержек](namespace-layout/REPORT.md), RFC v0.28. Завершены480 замеров,348 qualification cases и126 полных аудитов Windows/WSL. Новый формат помогает общим данным, но unique-content deep-tree остаётся отрицательным контролем. Полный G1/M0 открыт.

> Предыдущий этап: [пакетные правки CAS namespace и совместимый identity fast path](namespace-opt/REPORT.md), RFC v0.27. Windows/WSL: по240 fresh-clone paired samples,103 qualification case records, одинаковые итоговые CAS-ID и полный аудит каталогов. Выигрыш времени сопровождается ростом batch RSS; глубина1024 всё ещё не проходит25мс. Полный G1/M0 остаётся открытым.

> Предыдущий этап: [страничный CAS namespace до10M записей](namespace/REPORT.md), RFC v0.26. На хост:42 qualification records,1591 samples, полный аудит записей и CAS-графа; matched durable controls и1000 старых snapshots. Плоское дерево проверено, глубина1024 даёт отрицательный latency result. Полный G1/M0 остаётся открытым.

> Предыдущий этап: [пакетный импорт и атомарные правки дерева CAS](capture/REPORT.md), RFC v0.25. Пакеты с лимитом байт, indexed put, generation-fenced EditBatch и старые roots проверены на Windows/WSL. По735 timing samples,35 positive source records +1 подтверждённое ограничение live ingress,34 action и34 numeric regression records. Импорт1024:98,7/58,6мс; одна явная правка:4,0/6,2мс. Два совпавших scan не доказывают атомарность: сохранён воспроизводимый контрпример. Аудит96324 проверок; M0 остаётся открытым.

> Предыдущий этап: [снимки исходников и реальные действия в общем CAS](execution/REPORT.md), RFC v0.24. Конечный путь source snapshot → процессы → CAS/AC → fresh consumer проверен на Windows/WSL без output tree. На хост: 34 case records (Windows: 31 сценарий и 3 явных ограничения), 34 группы регрессии, 160 benchmark samples. Исправлен дефект проверки action-definition при AC hit; отрицательный контроль сохранён. Полный capture дорогой: 1024 файла — 1,29 с Windows / 4,63 с WSL. Общий phase-free interpreter, полный G1/G4/G2/M0 pass и production stability не заявляются.

> Предыдущий этап: [общая CAS / локальный AC / evaluator композиция](composition/REPORT.md). RFC v0.23; canonical256-bit keys, единая metadata arena,35 групп correctness на Windows/WSL, пять serial benchmark-блоков,100k unrelated ×1k/10k demand. Exact bypass подтверждён SQL authorizer и63-байтным target read. Ошибки, квоты, cancel, crash/retry и reader/GC lifetime проверены. Уточнена исходная условность S14; полного G2/M0 pass и production stability нет.

> Следующий этап: [ограничение retained packs, квоты и восстановление relocation](quota/REPORT.md). RFC v0.22; по 19+1 групп correctness Windows/WSL, пять serial benchmark-блоков Q16/32/64MiB. Проверены writer admission, cancellation/death, полный maintenance ceiling, SQLite FULL и сбои publication/resume. Общий logical-file budget ограничил рост при живых readers; учтена цена metadata/maintenance reserve. Финальная CAS/AC/scheduler композиция и G2/M0 остаются открытыми.

> Этап от 2026-12-06: [P04: layout и process-scoped reader guard](readpath/REPORT.md). RFC v0.21; по 108 correctness-сценариев Windows/WSL, 15 150 ответов основной серии. На depth1M + unrelated100M warm acquire p95 короткого guard 0,0334 / 0,0098 мс. Разделены стоимость lookup, полный процесс, WAL и задержанный GC. Quota/backpressure и интеграция с pack-backed CAS остаются обязательными; G2/M0 не закрыты.

> Этап от 2026-12-05: [P03–P05: native storage до 100M, миллионные графы, 40 000 seeded прогонов Windows/WSL, selective chunks, отмена и I/O workers](g2suite/REPORT.md). RFC v0.20; [полная карта приемки](g2suite/ACCEPTANCE.md) и [ADR-002](g2suite/ADR-002.md). Исправлены relocation byte admission и cancellation; отрицательные результаты, повторный strict-serial набор и ограничения сохранены. G2 и M0 остаются открытыми.

> Этап от 2026-12-05: [pin-group разных корней: полный lifecycle, первый результат и восстановление](multipin/REPORT.md). RFC v0.19; 54 correctness-сценария и 44 440 ответов. Для 1000 разных корней большого fixture пакет ускорен в 11,17× / 50,24× Windows/WSL, но первый результат задержан до 51,20 / 28,60 мс. N=1 имеет отрицательный результат. Production batching policy, P03/P05 и M0 остаются открытыми.

> Предыдущий этап от 2026-12-05: [сессионный lease одного корня, GC/recovery и 44 440 запросов Windows/WSL](session/REPORT.md). RFC v0.18 фиксирует проверенный узкий вариант повторного доступа: 91,4× / 193,7× для пакета из 1000 чтений большого fixture с учетом первой публикации и release. Единичный запрос не получил устойчивого выигрыша. Это не ускорение произвольной сборки; первый доступ, P03/P05 и M0 остаются открытыми.

> Предыдущий этап от 2026-12-05: [стоимость lease sync и SQLite commit, 6000 вызовов Windows/WSL с контрольными вариантами](lease-cost/REPORT.md). RFC v0.17 фиксирует причину основного расхода в текущем exact path: в WSL около 97% acquire занимают sync lease-файла и commit. Это диагностика без изменения алгоритма или долговечности; WSL latency gate и M0 остаются открытыми.

> Предыдущий этап от 2026-12-05: [native exact lookup, глубина 1M и 100M посторонних записей на SSD E](g2/REPORT.md); [ведомость приемки M0 и остаток работ](M0-GATES.md). RFC v0.16 уточняет границу M0/M1/M2. Измерение reader не закрывает P03/P05 или весь G2; M0 остается открытым. Таблица stress ниже — историческое состояние исходной диагностической кампании, уточняемое последующими отчетами.

> Предыдущий этап от 2026-12-05: [Merkle-снимки исходников в CAS, snapshot-only исполнение и стоимость](trees/REPORT.md). RFC v0.15; проверен ограниченный переносимый профиль, общий VFS и M0 остаются открытыми.

> Предыдущий этап от 2026-12-05: [исполняемый DAG, CAS без output tree, локальный AC по умолчанию и восстановление задач](actions/REPORT.md). RFC v0.14 закрепляет также направление source Merkle snapshot; полное дерево/VFS еще не реализовано, M0 остается незавершенным.

> Предыдущий этап от 2026-12-05: [гибель supervisor, защита workers, поколенческая блокировка и стоимость](recovery/REPORT.md). RFC v0.13; M0 остается незавершенным.

> Предыдущий этап от 2026-12-05: [общий бюджет нескольких workers, восстановление и пропускная способность](workers/REPORT.md). RFC v0.12; M0 остается незавершенным.

> Предыдущий этап от 2026-12-05: [общий бюджет Rust-записей и SQLite, ошибки OOM и стоимость](shared-memory/REPORT.md). RFC v0.11; M0 остается незавершенным.

> Дополнение от 2026-12-05: [полное сравнение PBE и Bazel по времени и памяти](bazel-comparison/REPORT.md), [проекция записей и граф на 10 000 исходников](projection/REPORT.md), [closure](projection/CLOSURE.md) и [повторный запуск](projection/REPLAY.md). RFC обновлен до v0.10. Ниже сохранен исходный отчет диагностической кампании; M0 остается незавершенным.

# PBE: отчет о M0-диагностике и проверке идей P00–P16

Дата: 5 декабря 2026. Ветка: `poc/m0-benchmarks-20261205`.

**Завершен локальный диагностический проход по всем 17 идеям на Windows и WSL:
34 актуальных результата, по 17 на среду. Полное тестирование по RFC и M0 НЕ
завершено.** Это полный отчет о выполненной работе, а не утверждение, что вся
исследовательская программа прошла. Ни один общий gate G0–G6 здесь не объявлен
пройденным. Mac/Linux ARM64 отложены по указанию владельца; остальные пропуски
ниже перечислены отдельно и не объясняются отсутствием этих машин.

## Что опубликовано

- [Адаптированный RFC](../docs/architecture/RFC-001.md), исходные PDF и полный
  извлеченный текст v0.4. SHA-256 PDF:
  `f249320524d1eca25e005436e183a0d1a25017c728319f3cb6d685fa61adfbd0`.
- [Протокол базовой кампании](PROTOCOL.md), [дополнение и поправки](SUPPLEMENT-PROTOCOL.md),
  [воспроизведение](REPLAY.md), [частичный conformance lock](../conformance/bazel-9.3.3.lock.json).
- Исходники моделей, Rust-проб, harness, [сырые результаты](results/),
  [машинная сводка](results/summary.json), [точные снимки измеренных исходников](source-snapshots/).
- [Журнал каждого действия](activity/actions.jsonl) и полный stdout/stderr команд.
  Предшествующие запросу журналирования действия помечены retrospective;
  их первоначальное время не выдумывается. Журнал не является OS-wide audit trail.

## SkyWalker: что переиспользовано

Проверен `JSGette/bazel`, ветка `skywalker/m0-m3-20261113`, commit
`7cc6eebba2b4a5d8e5ac4cc8609521dae52359c8`; реализация закреплена также на
`425086be9595ab9aa54cd3eeddc3487c2946e56a`. Ссылки на конкретные файлы — в RFC.

Из ByteBudget перенесен контракт: заем удерживает родительский кредит после
закрытия owner; close идемпотентен; резервирование не доказывает RSS. Из SQLite
store — транзакционная публикация record/edges/binding и тесты commit boundaries.
Из build integration — причинный latch с отрицательным барьерным контролем.
Из codec-аудита — явный admission конечного набора типов и различение None/omitted.
Из harness — сохранение неудачных прогонов, полная стоимость producer+consumer,
раздельный учет durable publication и subscriber delivery. Код Java напрямую
в Python/Rust не переносился; это новые исследовательские реализации контрактов.

Исторические 15 604 actions, отдельные 23/23 runfiles, старые suite totals и
Datadog timings не засчитывались как новые результаты PBE. Пейджинг
configured-target result не доказывает восстановление всей semantic closure.
Provider definitions, runfiles/depsets, configurations, actions и late consumers
должны проверяться отдельно; в текущей реализации эта граница остается открытой.

## Стенд и измерения

Windows: `Windows-10-10.0.26200-SP0`, Python 3.11.9,
32 logical CPU, память 31.7 GiB.
WSL: `Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.39`, Python 3.12.3,
память гостя 19.5 GiB. Это один физический
компьютер, а не независимые машины. Windows scratch — NTFS, Linux scratch — ext4
`/var/tmp`. VM/антивирус/power policy/фоновые пользовательские процессы не
контролировались. Файлы исходников WSL находятся на `/mnt/c`.

Использованы официальные проверенные по SHA-256 Bazel9.3.3, source commit
`b592da4fc035ac04d163aa8700b594793edadba5`, Rust1.94.0, starlark0.14.3,
RocksDict0.3.29, protobuf7.36.2, OTel SDK1.46.1. SQLite версии:
Windows 3.45.1, WSL 3.45.1.
[Dependency ledger](results/dependency-ledger.json) содержит 184
Cargo packages, включая сам probe и target-specific closure, и 20
Python distributions, включая инструменты окружения. Features/licenses записаны;
это не измерение linked-size и не закрытый production dependency budget. `sha2`
объявлен прямой Rust-зависимостью, но в этих probes не используется.

Базовые пары чередуют порядок AB/BA; n=5. Приведены только описательные медианы;
min/max и все наблюдения сохранены. RFC требует >=10 пар и больше выборок для
p95: эти требования **не выполнены**, поэтому статистической qualification нет.
Для коротких операций шум/аллокации/разные представления особенно существенны.
Fresh process означает холодный процесс, а не сброшенный OS page cache.
CPU worker не включает все процессы на Windows; sampled RSS с шагом 10 мс — нижняя
оценка, и его нельзя выдавать за общий предел памяти. OS high-water mark worker
записан отдельно; descendants и collector требуют дальнейшего полного учета.

UTC Windows и WSL не синхронизирован для исследований. Измеренное смещение WSL
от midpoint Windows: -36.749 с
при неопределенности ±1.945 с.
Используются monotonic durations и порядок добавления записей, а не разности
межсистемных UTC timestamps.

## Численные результаты

| Наблюдение | Windows | WSL | Единица |
|---|---:|---:|---|
| Точный поиск, 100k зависимостей + 100k посторонних | 7.749 | 3.571 | мс |
| Открытие БД для того же поиска | 1.235 | 0.266 | мс |
| Точный поиск, 1M + 1M после индексов | 1.684 | 14.234 | мс |
| Открытие БД 1M + 1M | 1.365 | 0.294 | мс |
| SQLite: случайные чтения 10k записей | 281698.076 | 525451.422 | операций/с |
| RocksDB: те же чтения | 1967419.533 | 2133637.846 | операций/с |
| SQLite: синхронные коммиты по 100 записей | 937.349 | 838.061 | коммитов/с |
| RocksDB: те же коммиты | 1153.115 | 909.241 | коммитов/с |
| Фазовый барьер, 0,1 с + subprocess 0,1 с | 243.215 | 217.698 | мс |
| Перекрытие той же работы | 142.227 | 117.316 | мс |
| Снижение wall time в синтетической паре | 41.522 | 46.125 | % |
| Rust packed codec: кодирование + декодирование 10k | 0.710 | 0.342 | мс |
| Rust serde_json: кодирование + декодирование 10k | 5.582 | 3.017 | мс |
| Ручной OTLP subset: 1k сообщений | 0.655 | 0.533 | мс |
| Generated protobuf: 1k сообщений | 0.108 | 0.124 | мс |

Packed codec занимает 228,894 байт против
327,781 JSON, но он возвращает tuples/strings, а JSON —
динамические Value/maps. Это полезный локальный сигнал, не доказанный выигрыш
движка. Layout probe также сравнивает размещение и аллокации, а не scheduler.
У SQLite и RocksDB одинаковые данные, WAL и синхронные commit boundaries, но
разные полные memory budgets и внутренние операции; замена store не одобрена.
Commit/s в таблице — батчи по 100, их нельзя подписывать records/s.

На 100k графе Windows exact lookup имеет наблюдения выше 5 мс; лимит RFC не доказан.
В дополнительном 1M-прогоне медиана WSL составляет 14.234 мс,
тоже выше 5 мс: нулевой обход графа сам по себе не закрывает latency gate.
Отдельный лимит warm≤1 мс также не доказан. Supplement1M использует исправленную
схему с индексами, поэтому его нельзя выдавать за чистый slope-тест относительно
старой 100k схемы. SQL authorizer запрещает чтение edges и изменение любых таблиц,
кроме pins, во время lookup; IO traps ловят Python source access, не все native
syscalls. Сам Store — Python/SQLite reference, не native PBE engine.

## Результаты всех идей и решения

`diagnostic pass` означает только успешность объявленного малого эксперимента.

| Идея | Evidence | Что проверено | Решение / незакрытая граница |
|---|---|---|---|
| P00 Таймеры, typed OTLP и локальный журнал | [Windows](results/windows-v1/P00.json) / [WSL](results/wsl-v1/P00.json) — diagnostic pass | Реальные protobuf-сообщения; 1k/100k; 5×100 мс калибровки | Нативная стоимость SDK, 10M событий, process-tree CPU и бюджеты не доказаны |
| P01 Персистентное каноническое дерево | [Windows](results/windows-v1/P01.json) / [WSL](results/wsl-v1/P01.json) — diagnostic pass | 1k/10k ключей, 100 снимков; медиана чтений на edit 11,5→12,5 | 10M/1k снимков и VFS не проверены; dict-контроль не имеет равной долговечности |
| P02 Приватные представления и пути | [Windows](results/windows-v1/P02.json) / [WSL](results/wsl-v1/P02.json) — diagnostic pass | Копии изолированы; traversal отклонен; capabilities ОС записаны | Нет race-safe handle API, reparse/ABA/watch overflow; строгий режим не поддержан |
| P03 SQLite против RocksDB | [Windows](results/windows-v1/P03.json) / [WSL](results/wsl-v1/P03.json) — diagnostic pass | Оба реальных движка; WAL включен, FULL/sync; одинаковые ключи/данные/батчи | Разные полные memory budgets; нет packs, 100M, full-disk/power-loss паритета. Оставить SQLite reference |
| P04 Exact hit и root lease | [Windows](results/windows-v1/P04.json) / [WSL](results/wsl-v1/P04.json) — diagnostic pass | Fresh process, SQL authorizer, IO traps; 100k и 1M; revoke/corrupt/GC | Порог задержки не квалифицирован; 100M посторонних и восстановление orphan lease отсутствуют |
| P05 Дисковое состояние и byte budget | [Windows](results/windows-v1/P05.json) / [WSL](results/wsl-v1/P05.json) — diagnostic pass | Цепочка 100k без рекурсии, 10k fan-in/waiters, вложенные leases | Модель, не полный typed evaluator; 1M waiters, fairness и общий лимит 512MiB не доказаны |
| P06 Повторное использование по наблюдениям | [Windows](results/windows-v1/P06.json) / [WSL](results/wsl-v1/P06.json) — diagnostic pass | 10k последовательных правок и отдельно 10k независимых 10-edit schedules | Модель selector/absence/glob/env; capture Starlark и producer+4/+10 на настоящих правилах отсутствуют |
| P07 Запуск до конца discovery | [Windows](results/windows-v1/P07.json) / [WSL](results/wsl-v1/P07.json) — diagnostic pass | Реальный subprocess проходит причинный latch; барьерный контроль не проходит | Discovery синтетическое; это не сравнение PBE с Bazel/Skymeld и не полный 1-секундный gate |
| P08 Общий producer и отмена | [Windows](results/windows-v1/P08.json) / [WSL](results/wsl-v1/P08.json) — diagnostic pass | 64 подписчика → 1 процесс; отмена инициатора; разные env; last cancel cleanup | Нет Job Objects/process groups для потомков и двустороннего REAPI |
| P09 Starlark и поля providers | [Windows](results/windows-v2/P09.json) / [WSL](results/wsl-v1/P09.json) — diagnostic pass | Реальные starlark-rust и Bazel: общий corpus, lambda, 2 отрицательных случая | Модель projection отдельно; нет full API, frozen providers/depsets/runfiles/aliases/closures |
| P10 Телеметрия и обязательный журнал | [Windows](results/windows-v1/P10.json) / [WSL](results/wsl-v1/P10.json) — diagnostic pass | Реальный SDK: HTTP503→200, одинаковый retry payload; 1000 required facts при sampling off | Нет BEP bridge, 100M flood, 16MiB общего бюджета, partial-success/429 и профилирования |
| P11 Настоящая семья правил | [Windows](results/windows-v1/P11.json) / [WSL](results/wsl-v1/P11.json) — diagnostic pass | Неизмененный native.filegroup в Bazel, cquery closure, повтор после edit | Только oracle baseline. PBE не исполняет эти правила; Go/Datadog/cohort еще не проверены |
| P12 Композиция | [Windows](results/windows-v1/P12.json) / [WSL](results/wsl-v1/P12.json) — diagnostic pass | 2 immutable views, edit isolation, переоткрытие соединения, lease+GC+fact | Модель, не native engine; 10 views, fresh-process late-consumption и полный chaos отсутствуют |
| P13 Компактное состояние runtime | [Windows](results/windows-v1/P13.json) / [WSL](results/wsl-v1/P13.json) — diagnostic pass | Нативный Rust: 100k contiguous против boxed, 5 циклов | Только размещение/аллокации; нет matched tuned Tokio/std scheduler. Собственный runtime отложить |
| P14 Компактный codec | [Windows](results/windows-v1/P14.json) / [WSL](results/wsl-v1/P14.json) — diagnostic pass | Нативный Rust, 10k записей, 20k malformed/truncated buffers | Разные decoded representations; нет whole-engine win, Miri/sanitizers/SIMD/allocator matrix. Кандидат, не promotion |
| P15 Узкий wire encoder | [Windows](results/windows-v1/P15.json) / [WSL](results/wsl-v1/P15.json) — diagnostic pass | 1000 сообщений декодированы официальным protobuf; unknown field и 4 malformed | Ручной Python encoder медленнее; сохранить generated protobuf и готовый transport; BEP/REAPI отсутствуют |
| P16 Append catalog | [Windows](results/windows-v2/P16.json) / [WSL](results/wsl-v1/P16.json) — diagnostic pass | 100 публикаций; torn manifest и поврежденный payload отклоняются | Нет восстановления предыдущего root, SQL-транзакций, operational state и concurrent GC; custom store отложить |

## Большой граф, crash и независимые seeds

На каждой ОС отдельный дополнительный прогон построил 1M dependency records и 1M
посторонних records. Пять новых процессов читали root при запрещенном обходе
ребер и Python source IO. GC при живом root lease удалил ровно 1M посторонних
records, сохранив цепочку. Время GC: Windows
29.142 с, WSL
9.039 с. Полный wall
дополнения: Windows 230.027 с, WSL
158.753 с, включая создание данных.

Каждая среда прошла 10000 независимых mutation schedules ×10 edits и 10000
перестановок закрытия owner/заемных leases. В базовом P06 поле `seeds:10000`
ошибочно называло число последовательных edits от одного seed; это явно
исправлено в сводке, а исходные receipts сохранены. Нельзя суммировать эти два
набора как одинаковые независимые испытания.

Четыре реальных принудительных завершения child process проверили атомарность:
после record, после edge, после binding до commit — новый root/edge/binding
отсутствуют; после commit — присутствуют все три. SQLite integrity_check=ok.
Это process-crash evidence, не имитация потери питания. Orphan leases после
гибели владельца пока не восстанавливаются: возможен безопасный retention leak,
поэтому production lifecycle gate открыт.

## Ошибки, исправления и неподходящие варианты

1. Начальная Rust-сборка не прошла из-за измененного API Module в starlark0.14.3.
   Применен `Module::with_temp_heap`; обе нативные сборки прошли.
2. При review Store.put/bind обнаружена неатомарная autocommit-публикация.
   Транзакция стала обязательной, fault trigger подтверждает rollback record+edges.
3. Windows v1 P09 неверно ожидал отказа lambda. Независимый Bazel oracle
   подтвердил поддержку; corpus исправлен, исходный failure сохранен.
4. Windows v1 P16: fsync read-only descriptor дал EBADF. Публикация теперь
   выполняет write/flush/fsync на одном writable descriptor. Это исправление
   переносимости, а не доказательство Windows directory durability.
5. Большой Windows GC выявил `SCAN edges` на каждом FK-check удаления. Прогон
   остановлен на 217,153 с total wall; его результат не засчитан. Добавлены индексы
   edges.child/bindings.value/pins.value. Повторный 1M GC завершился; старые query
   plans, команда остановки проверенного task-owned PID и лог сохранены.
6. `/tmp`-содержимое WSL исчезло между вызовами после успешной установки;
   точная внешняя причина не установлена. Рабочие данные перенесены в `/var/tmp`.
7. Отдельно сохранены ошибки cp1252/UTF-8 в выводе/metadata, shell quoting,
   отсутствующий Get-FileHash, offline Cargo metadata и диагностический rowid
   запрос к WITHOUT ROWID. Они не засчитываются как дефекты сравниваемых движков.
8. Ручной OTLP encoder проиграл generated protobuf в данном узком Python
   измерении; general transport не заменяется. Custom catalog не имеет parity
   восстановления/транзакций/GC, поэтому откладывается независимо от скорости.

## S01–S20 и незавершенная программа RFC

| Stress | Требование | Фактическое покрытие |
|---|---|---|
| S01 | Sparse inventory 100M | 100k/1M unrelated exact fixture; 100M не выполнен |
| S02 | Deep 1M | 1M store dependency chain/leased GC выполнены; evaluator только 100k |
| S03 | Wide fan-in/out 1M | 10k fan-in; 1M и fan-out не выполнены |
| S04 | Diamond 1M | Не выполнен |
| S05 | Overlay 1M/10M, 100/1k snapshots | 1k/10k ключей и 100 снимков; полная шкала не выполнена |
| S06 | 10k selector edits | 10k edits +100k проверок в 10k независимых schedules модели; native capture не выполнен |
| S07 | FS policy/races/watch overflow | Статические paths/copies/capabilities; races/overflow не выполнены |
| S08 | 64-view cohorts | 64 подписчика одного subprocess; native graph/REAPI cohort не выполнен |
| S09 | 100k early actions | Один child + latch +5 timing pairs;100k не выполнен |
| S10 | Store 100M/quota/full-disk | 10k comparative writes;2M store records supplemental;full-disk не выполнен |
| S11 | Crash/recovery | 4 real process-kill publication points;power-loss/orphan-owner recovery не выполнены |
| S12 | Remote chaos | Не выполнен |
| S13 | 100M telemetry flood | 100k local facts,1000 required events,503 retry;100M/16MiB не выполнены |
| S14 | 24h soak | Не выполнен |
| S15 | Unsupported semantics | 2 native language errors,4 model provider rejections; полный inventory не выполнен |
| S16 | Real Datadog/Go bundle | Bazel filegroup baseline;полная PBE semantic closure не выполнена |
| S17 | 1M parked continuations | 10k disk wait rows;full runtime1M не выполнен |
| S18 | 10M compact records | 10k codec/100k layout;10M/miri/sanitizers не выполнены |
| S19 | Wire flood/parity | 1000 узких OTLP сообщений;BEP/REAPI/flood не выполнены |
| S20 | Custom DB transaction/fault parity | Torn/corrupt rejection;durability/transactions/GC parity не выполнены |

G1: immutable/VFS — модели и статические случаи, hostile-native policy открыт.
G2: disk/evaluator — store механизмы проверены частично, полного evaluator нет.
G3: reuse — модель проверена, реальная экономика/closure отложена.
G4: phase/actions — причинные и cancellation probes, полного native execution нет.
G5: language/telemetry — частичные реальные библиотеки, полного API/BEP нет.
G6: dependency/implementation selection — ledger есть, полный integrated budget
и паритет альтернатив не доказаны. **G0 = NO-GO для заявления о готовом M0.**

Следующий необходимый этап — ограниченный native vertical slice с реальной
filegroup semantic closure и fresh-process late consumer, затем тот же workload
для store/runtime/codec сравнений, owner recovery/process containment и полный
учет OS ресурсов. После этого — исходные масштабы и stress matrix; отдельно
отложенные владельцем Mac/ARM. Прототипирование законченных product-функций до
этого не следует из текущих результатов.

## Как проверить отчет

Все ссылки P00–P16 ведут к актуальным receipts. Первичные ошибки остаются в
`windows-v1`; актуальные P09/P16 — в `windows-v2`, остальные — v1. WSL — v1.
Supplemental receipts и phase journals находятся рядом. SHA исходников и протокола
в каждом базовом результате сверены со снимками; исходный неудачный integration.py
восстановлен по точному SHA и сохранен, а не заменен исправленным файлом.
`summary.json` строится скриптом `summarize.py`, этот отчет — `report.py`.
Полные размеры и output hashes доступны в журнале. Старые незавершенные логи
не удалены ради чистой статистики. Ветки main и SkyWalker не изменялись.
