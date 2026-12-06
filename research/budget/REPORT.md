# Общий бюджет памяти в минимальной CAS/AC/evaluator композиции

Решение: **qualify-b4-finite-composition-admission**. Квалифицирован ограниченный общий путь SQLite CAS + локальный AC + evaluator на Windows/WSL. Полные G2/G0/M0 остаются открытыми.

## Что сделано

Повторно использованы неизменяемая композиция c3, state machines evaluator/worker из v9 и точное чтение pg1. Добавлен общий ledger с атомарным предварительным резервированием и RAII. Новый allocator, runtime или формат CAS не вводились. Артефакты и source/plan/context/target остаются в CAS; local AC включен по умолчанию, output base отсутствует.

RAM-профили: 64/128/256/512 МиБ. Runtime резервирует 4 МиБ, platform overhead — 8 МиБ, SQLite — B/4, Store scratch — 4 МиБ, evaluator — 4 МиБ. Worker резервирует стек, payload и очереди до запуска, освобождает после join и уничтожения каналов. Атомарный буфер отдельно допускается до B/8; удерживающий Arc сохраняет резерв. SQLite получает настоящий native hard-heap limit.

Проверки различают резерв, фактические requested Rust allocations, native SQLite current/high-water и peak RSS. Дисковая квота задается отдельно. Размеры источника, policy, control lines, metadata copies, directory inventory и relocation trace ограничены до пропорционального роста. Relocation возвращает последние 32 снимка и явное число пропущенных.

Полный перечень владельцев, время жизни и ограничения приведены в [OWNERSHIP.md](OWNERSHIP.md); исходные требования — в [PROTOCOL.md](PROTOCOL.md).

## Итоговая квалификация b4

На **каждой ОС**: 10 000 seeded schedules модели ledger (640 000 шагов), 64 раунда настоящей конкуренции 16 потоков; 10 000 интегрированных CAS I/O schedules; 16 проверок worker inputs; четыре RAM-профиля с отказом/повтором в одном процессе; 34 группы прежней composition correctness/recovery/reader/GC. Все 120 сочетаний shape/workers/subscribers/cancel покрыты.

Модель независимо воспроизвела 77 088 допусков и 244 468 отказов. Проверены переполнение счетчика, наблюдающий отрицательный контроль, удержание буфера последним Arc, rollback вложенного допуска. Worker inputs включают валидный 1 МиБ payload, checksum mismatch, short read и missing file.

В каждом RAM-профиле native SQLite allocation failure откатывает транзакцию; исчерпание Store/worker reserve и oversized atomic value дают ResourceExhausted, затем допустимый запрос проходит без перезапуска. Значение ровно B/8 проходит при общем резерве ровно B. SQL native live возвращается к нулю, ledger — к двум базовым leases / 12 МиБ. RSS остается ниже соответствующего профиля.

В stress исходный файл удален до вычисления: workers читают реальные диапазоны CAS-пакета и сверяют SHA256. Проверены независимые I/O и общий producer, 1/4/8/16 workers, 1/2/4/16/64 subscribers, отмена первоначального/всех subscribers, generation fence и отказ поздней completion. Проверка Python независимо восстанавливает IDs, значения и число producer executions.

| Метрика b4 | Windows | WSL |
|---|---:|---:|
| Интегрированные schedules | 10000 | 10000 |
| Отмена последнего/всех subscribers | 4001 | 4001 |
| p99 cancel + worker join, мс | 17.851 | 22.934 |
| Максимум cancel + join, мс | 66.417 | 115.540 |
| p99 полного cancel-запроса, мс (верхняя граница) | 73.952 | 148.282 |
| Максимум полного cancel-запроса, мс | 203.469 | 271.560 |
| Peak charged в stress, МиБ | 53.00 | 53.00 |
| Peak Rust requested в stress, МиБ | 0.12 | 0.12 |
| Peak SQLite requested в stress, МиБ | 0.21 | 0.21 |
| Peak RSS долгоживущего stress-процесса, МиБ | 10.40 | 13.75 |

Порог отмены p99≤1с сохранен. Qualification запускалась с возможным перекрытием других qualification: это измерения нагруженного локального хоста. Сумма loop+join не включает промежуточную диагностическую обработку. Поэтому отдельно выполнены 1000 all-cancel запросов на ОС (25 повторов × 2 shapes × 4 workers × 5 subscriber counts): **время всего нативного запроса до освобождения ресурсов** также проходит порог. Оно включает даже работу до отмены и дает консервативную верхнюю границу cleanup. Финальная сериализация ответа/observer идут позже. Это не обещание предельной задержки произвольного системного I/O; 10k schedules не являются 24-часовым soak.

## Цена admission: тот же бинарник, serial-host

После обеих квалификаций — O3/fat LTO/native CPU, 5 блоков с чередующимся порядком enforce/observe, 160 измерений + 32 сохраненных warmup на ОС. Observe отключает admission/native heap cap только как диагностический контроль. Точный AC hit и настоящий miss сравниваются при 1k/10k chain; перед miss binding удаляется. Все результаты и IDs совпали.

Время включает parse/open/работу/close/teardown нативной операции; не включает финальную сериализацию ответа и Python observer. Полные process-wall/RSS/raw receipts также сохранены. Данные прогреты подготовкой; это не cold-device тест, не сравнение с Bazel и не утверждение глобального ускорения.

Таблица: медиана времени enforce и медиана пяти **парных** отношений enforce/observe. Отношение >1 означает накладные расходы. Пять повторов не дают основания трактовать небольшие отличия как устойчивый выигрыш.

| RAM, МиБ | Demand | Операция | Windows, мс | W ratio | WSL, мс | L ratio |
|---:|---:|---|---:|---:|---:|---:|
| 64 | 1000 | exact | 1.365 | 1.004 | 0.832 | 1.005 |
| 64 | 1000 | build | 42.069 | 0.991 | 122.651 | 1.011 |
| 64 | 10000 | exact | 1.370 | 0.978 | 0.822 | 0.959 |
| 64 | 10000 | build | 341.478 | 1.006 | 927.936 | 1.005 |
| 128 | 1000 | exact | 1.431 | 0.987 | 0.851 | 1.101 |
| 128 | 1000 | build | 42.472 | 1.004 | 124.208 | 1.010 |
| 128 | 10000 | exact | 1.430 | 1.021 | 0.808 | 1.008 |
| 128 | 10000 | build | 338.530 | 1.002 | 933.361 | 1.010 |
| 256 | 1000 | exact | 1.384 | 1.002 | 0.866 | 1.088 |
| 256 | 1000 | build | 42.779 | 1.002 | 123.389 | 1.004 |
| 256 | 10000 | exact | 1.464 | 1.029 | 0.832 | 1.003 |
| 256 | 10000 | build | 357.757 | 1.023 | 931.869 | 0.996 |
| 512 | 1000 | exact | 1.398 | 1.001 | 0.904 | 1.086 |
| 512 | 1000 | build | 42.804 | 1.015 | 122.138 | 0.981 |
| 512 | 10000 | exact | 1.397 | 0.924 | 0.840 | 0.984 |
| 512 | 10000 | build | 339.024 | 0.982 | 924.911 | 0.998 |

Все выбросы, min/max парных отношений и peak RSS по каждой точке находятся в [summary.json](summary.json). Порог ускорения не вводился: обязательная цель — корректное ограничение памяти, а измерение показывает его стоимость. Observe не является кандидатом к выбору.

## Ход работы, ошибки и границы

b1 собрался и прошел Windows composition; b2 добавил streamed stress; b3 прошел оба host proof и composition. При чтении исходников найдены накопление relocation snapshots и копирование metadata до проверки размера. Их устранение в b4 потребовало повторить квалификацию до performance. Сохранены предварительные источники и результаты; они не подменяют финальные b4.

Исчерпание native heap, oversized value, повреждение metadata/generation/policy и шесть publication crash points — ожидаемые отрицательные пробы. Незапланированных native OOM/abort в итоговой квалификации нет. В журнале сохранены read-only PowerShell parser error, исправление config в еще не запущенном benchmark harness и два неудачных запуска latency-wrapper: Python импортировал одноименный composition/proof.py и остановился на argparse до native вызовов. Путь импорта исправлен; неуспешных native samples эта ошибка не создала.

Квалификация относится к **coarse component windows** конечной композиции. Post-run Rust assertion обнаруживает нарушение окна, но не предотвращает произвольное новое выделение; это не универсальный per-object ByteBudget. Platform headroom подтвержден наблюдениями, не теоремой о любом allocator/OS. Каждый reader process имеет отдельный лимит; общий лимит машины не заявляется. Частичный отказ spawn разобран по коду, но не инжектировался.

Следующий обязательный мост G2/P05: потоковые крупные seed/cleanup/GC, demanded1M graphs и собственная квалификация новой CAS256 схемы при inventory1M→100M и фиксированном demand в 512 МиБ. Старый v9 масштаб не наследуется автоматически. После этого — G1/G4 coherence/causality, G5/G6 решения и общий G0 review. Namespace tuning остается замороженным, G3 generalized reuse — DEFER. Native Mac/ARM отложены владельцем.

## Воспроизведение и доказательства

Независимый архивный аудит: **44631 проверок**. [REPLAY.md](REPLAY.md), [аудитор](audit.py), [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json), [Windows ZIP](evidence/windows.zip), [WSL ZIP](evidence/wsl.zip), [журнал действий](../activity/actions.jsonl). Большие БД и binaries сохранены на E:/E:-backed ext4.

Windows b4 SHA256: `0cd05ca2e32a979f5dba93426fcaf5797cfa4a40f844e5f39aa7499ea7d4e169`.
WSL b4 SHA256: `40fa79dc52230562553f33259c0e1c0c9eae7fd2b9c90d09661a966859698843`.
