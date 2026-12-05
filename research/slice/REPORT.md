# Нативный filegroup-срез: результаты Windows и WSL

Дата: 2026-12-05. Ветка: `poc/m0-benchmarks-20261205`.

**Завершен согласованный нативный срез producer → durable store → fresh consumer.**
Rust-процессы сохраняют и восстанавливают заявленный интерфейс filegroup, сверенный
с настоящим Bazel 9.3.3. На каждой ОС прошла 21 группа проверок, 10 полных циклов,
50 exact lookup в свежих процессах и 50 в одном процессе. **Полный M0 остается
незавершенным:** этот результат не закрывает G0–G6 и не доказывает общую
совместимость с Bazel. Предыдущая кампания P00–P16 и ее ограничения сохранены в
[общем отчете](../REPORT.md).

## Что реализовано

[Rust CLI](../native/src/bin/pbe-slice.rs) имеет команды produce, consume, exact,
warm, unbind, revoke, counts и gc. [Нативный адаптер](../native/src/slice/filegroup.rs)
исполняет тот же BUILD.bazel через starlark-rust 0.14.3, собирает объявления
filegroup и вычисляет их конечную семантику. Java-объекты Bazel не переносятся.
Поддерживаются `name`, `srcs`, `data`, обычные исходные файлы и ссылки на filegroup
в корневом пакете. Остальные атрибуты и виды правил не входят в контракт.

Сверяемые поля: `DefaultInfo.files`, файлы `default_runfiles` и `data_runfiles`,
их порядок и дедупликация, `files_to_run.executable`, owner/path/source артефакта
и workspace name. При единственном файле executable указывает на этот артефакт,
даже если это текстовый файл. [Aspect](oracle.bzl) получает эти значения из
настоящего native.filegroup. Полный Runfiles/FilesToRunProvider API, manifests,
Coverage InstrumentedFilesInfo и внутренний OutputGroupInfo не заявлены.

[SQLite store](../native/src/slice/store.rs) использует WAL/FULL, выключенный mmap
и cache_size 8 MiB. Записи неизменяемы; идентификатор — SHA256 от домена, типа,
длины/байтов данных и упорядоченных ссылок. Граф и binding публикуются одной
транзакцией. Каждый входящий FK имеет индекс, включая child в edges.

Exact lookup в одной writer-транзакции проверяет binding/admission, создает
lease и проверяет checksum корня. SQL authorizer запрещает чтение edges и запись
куда-либо, кроме leases. Корень содержит две ссылки: configured node и context.
Проверка всего графа не маскируется под exact lookup: используемые дочерние
записи проверяются позднее, во время hydration.

Lease связан с уникальным файлом и исключительной OS-блокировкой. Файл создается
и блокируется до публикации lease. GC получает writer-транзакцию и удаляет
только lease, чей lock удалось захватить. Живой владелец сохраняет достижимый
граф. Отсутствующий/испорченный lock останавливает сборку мусора; неизвестный
владелец не объявляется умершим по PID или таймауту. Файлы от смерти процесса до
публикации lease удаляются отдельным проходом под writer-транзакцией.

После выхода producer harness переименовывает его workspace в собственный
карантин. Consumer получает только DB, context, label и новый каталог output.
Он не получает путь к карантину. Дополнительно source API выключен по умолчанию:
только produce включает его, а unit test проверяет отказ до обращения к FS.
Во всех измеренных consumer/exact процессах счетчик source-access attempts равен
нулю. Это проверка API и недоступности исходного пути; независимого syscall trace
нет (`strace` отсутствовал). Изоляция от злонамеренного процесса того же пользователя
не заявляется.

## Корректность и аварии

Авторитетные прогоны: [Windows v3](results/windows-check-v3/correctness.json) и
[WSL v1](results/wsl-check-v1/correctness.json). В обоих — 21 группа:

| Проверка | Результат на обеих ОС |
|---|---|
| 8 целей: leaf, single, empty, bundle, as_data, left, right, diamond | Provider совпадает с Bazel, все материализованные байты проверены по hash |
| Повторная публикация одинакового снимка | Те же context/root IDs внутри одной конфигурации |
| Редактирование файла | Новый context; старый consumer по-прежнему восстанавливает старые байты |
| Miss, revoke, повреждение root/blob | Ошибка; после ошибки hydration lease не остается |
| Binding подменен другим корректным root | Несовпадение context/label отклонено |
| Lease существует, lock-файл отсутствует | GC отказывает, записи сохранены |
| Смерть после создания lock, до lease | Оставшийся файл удален GC |
| 9 отказов admission | Чужой атрибут/правило, glob, цикл, отсутствующий файл, выход из каталога, повтор цели, неверный тип srcs, внешний label отклонены |
| Смерть после record, после edges, перед commit | В новой DB нет частичного графа и binding |
| Смерть после commit | 34 записи, 64 ребра, 1 binding; свежий consumer успешно восстанавливает результат |
| Два живых владельца, unbind, смерть одного | GC снимает ровно 1 lease, сохраняет 34 записи для другого владельца |
| Выход последнего живого владельца | GC удаляет все 34 записи |
| Новый владелец после предыдущего цикла тоже убит | Его lease снят, все 34 записи собраны |

Producer failpoints вызывают `process::exit` без Rust unwinding. Владельцы lease
убиваются извне через subprocess.kill. Это проверки смерти процесса, не отключения
питания, файловой системы или диска. Отказы admission сгруппированы, поэтому
«21» означает число групп, а не количество отдельных assertions.

Неудачные попытки сохранены. [Windows v1](results/windows-check-v1/failure.txt)
выявил неподдержанный bare `*` в Starlark-prelude; исправлено на `**attrs` со
строгой проверкой полей. [Windows v2](results/windows-check-v2/correctness.json)
прошел 18 групп, после чего добавлены source gate и три дополнительных сценария.
Первый Linux build launcher завершился до компиляции из-за передачи PATH через
две оболочки; повтор с фиксированным task-local PATH успешен. Ранние ошибки Rust
компиляции и исправления также оставлены в [журнале](../activity/actions.jsonl).
Производительность измерялась только после финальных успешных проверок.

## Методика измерения

[Протокол](PROTOCOL.md) записан до реализации/прогонов.
[Harness](benchmark.py) создает 1 000 файлов по 256 bytes: 10 групп, в каждой
99 srcs + 1 data, и общий bundle. Получаются 990 files, 10 default runfiles,
1 000 data runfiles; материализация делает 2 000 отдельных файлов с `sync_all`.
Каждый из 10 циклов использует новую DB, новый producer и новый consumer.
Во всех циклах provider сверяется с [реальным oracle](oracle.py), а выходные
байты — с [манифестом входов](results/windows-bench-v1/input-manifest.json).

Полный wall — сумма двух интервалов spawn → exit. В нее включены чтение исходников,
Starlark, hashing, SQL, durable commit, pin, checksum, hydration, private copies,
release, запуск/выход процессов, сериализация JSON и ACK измерителю. Подготовка
fixture, переименование workspace, запуск Bazel и последующая проверка выходных
файлов находятся вне этих интервалов. Это полная стоимость двух нативных операций,
а не время всего исследовательского harness и не измерение общего build scheduler.

OS CPU: Windows GetProcessTimes; Linux разность RUSAGE_CHILDREN для строго
последовательных subprocess. Память: Windows peak working set / Linux VmHWM перед
ACK, когда native операция уже закончена. Это максимум отдельного из двух
последовательных процессов; не суммарная память машины, не decoded-byte charge
и не гарантия hard budget. Короткий участок выхода после ACK в снимок peak не входит.
Накладные расходы наблюдателя сохранены и не вычитаются.

Один физический компьютер, 32 logical CPU; Windows x86_64 на NTFS, Ubuntu x86_64
в WSL2 (kernel 6.6.87.2) с DB/workspaces/output на ext4 в `/var/tmp`.
Логи WSL записываются в checkout на `/mnt/c`. Прогоны шли последовательно:
Windows, затем WSL; параллельной компиляции во время измерений не было.
OS cache не очищался. Fresh process не означает cold filesystem cache.
Разница ОС/FS/виртуализации не позволяет приписать соотношение времени одному фактору.
UTC часов Windows/WSL не вычитаются друг из друга; интервалы монотонные.

Rust 1.94.0, `--locked --release`; зависимости закреплены в
[Cargo.toml](../native/Cargo.toml) и [Cargo.lock](../native/Cargo.lock):
starlark 0.14.3, rusqlite 0.43.0 + bundled libsqlite3-sys 0.40.0,
fs2 0.4.3, sha2 0.11.3. Observer использует Python/psutil из окружений предыдущей
кампании. Для каждого прогона сохранены SHA256 binary, oracle, исходников и протокола.
Контекст включает OS: одинаковые данные на разных ОС не обязаны иметь одинаковый root.

## Измеренные результаты

Здесь p50 — медиана, p95 — эмпирический nearest rank. При n=10 p95 равен максимуму.
Доверительные интервалы и квалификация хвостов распределения не заявлены.
[Полная статистика](results/summary.json), [Windows raw](results/windows-bench-v1/benchmark.json),
[WSL raw](results/wsl-bench-v1/benchmark.json), [воспроизводимый расчет](summarize.py).

| Метрика, n=10 | Windows p50 / p95 | WSL p50 / p95 |
|---|---:|---:|
| Полный process wall, ms | 3346.773 / 3447.382 | 2244.304 / 2305.432 |
| Полный OS CPU, ms | 945.313 / 1062.500 | 233.134 / 238.325 |
| Producer process wall, ms | 1454.048 / 1528.689 | 76.751 / 81.415 |
| Consumer process wall, ms | 1892.497 / 1918.693 | 2169.931 / 2236.814 |
| Starlark evaluation, ms | 3.205 / 3.245 | 2.157 / 2.832 |
| Hydration с integrity checks, ms | 13.685 / 14.217 | 9.242 / 9.886 |
| Materialization + sync_all, ms | 1861.042 / 1887.116 | 2149.966 / 2216.688 |
| Максимум native peak memory, MiB | 17.660 / 17.684 | 17.492 / 17.742 |
| Сумма observer CPU внутри интервалов, ms | 0.000 / 31.250 | 1.540 / 1.785 |
| Сумма observer ACK handshake, ms | 0.118 / 0.157 | 0.349 / 0.362 |

Нули CPU в Windows — результат дискретности OS accounting, не доказательство
нулевой стоимости. Медианы отдельных стадий могут не складываться в медиану целого.
На обеих ОС материализация доминирует в consumer. На Windows также велик producer;
без профиля syscall/FS/антивируса причина его отличия от WSL не установлена.

| Exact на той же sealed DB, n=50; ms | Windows p50 / p95 | WSL p50 / p95 |
|---|---:|---:|
| Fresh process целиком | 11.993 / 12.618 | 8.236 / 8.980 |
| Fresh DB open | 1.095 / 1.245 | 0.264 / 0.332 |
| Fresh lookup + durable pin + root integrity | 2.048 / 2.263 | 3.352 / 4.118 |
| Root integrity внутри lookup | 0.026 / 0.031 | 0.024 / 0.029 |
| Fresh release | 0.504 / 0.573 | 1.120 / 1.209 |
| Same-process lookup + pin + integrity | 1.172 / 1.296 | 2.150 / 2.420 |
| Same-process release | 0.466 / 0.547 | 1.101 / 1.209 |

Каждый exact прочел одну immutable record, не читал edges и не обращался к source
API. Hydration отдельного consumer прочла еще 2 009 записей. SQL authorizer counts
показывают разрешения на столбцы при подготовке SQL, а не физические page reads.
Exact pin намеренно durable и создает/синхронизирует lock-файл: эти миллисекунды
нельзя сравнивать с lookup без такого lifetime-контракта.

На benchmark DB — 2 081 records, 7 102 edges, 1 binding, 0 оставшихся leases.
DB после закрытия процессов занимает 4.078 MiB на Windows и 4.043 MiB в WSL.
Подробности классов объектов, encoded sizes и непокрытых размеров — в
[closure ledger](CLOSURE.md). Размер базы заметно превышает 256 KB полезных
байтов: JSON IDs/refs, flattened depsets, индексы и SQLite pages оплачиваются явно.

## Что переносится из SkyWalker и что следует из результата

Сохраняются принципы, проверенные в [аудите RFC](../../docs/architecture/RFC-001.md):
atomic publication, typed immutable closure, explicit owner lifetime и учет
полной стоимости. GC использует inbound indexes, необходимость которых обнаружила
предыдущая миллионная модель. Утечка pins после смерти владельца устранена в этом
нативном срезе через OS lock recovery; старую Python-модель и ее исторический
результат задним числом не меняли. Java-код SkyWalker здесь не выдается за Rust
реализацию. ByteBudget и delayed parent credit еще не интегрированы в этот CLI.

Результат дает работающую базу для следующего M0 шага: учет decoded bytes и
ограниченный admission при загрузке этого реального графа, конкурентные producer /
consumer / GC traces и увеличение объема с тем же oracle. Затем — более широкий
контракт providers/actions, scheduler и интегрированные G0–G6. Оптимизацию
материализации следует сравнивать при одинаковом durability и числе copies;
отдельного matched эксперимента по отмене fsync в этой кампании не было.

## Оставшиеся границы

- Срез ограничен заявленными полями filegroup. `load`, `glob`, `select`, внешние
  репозитории, generated artifacts, другие правила/атрибуты, полноценные Starlark
  frozen heaps/closures и общий Bazel API не реализованы.
- Лимиты admission: 10 000 объявлений, 10 000 исходных файлов, глубина 128,
  файл до 16 MiB, суммарные source bytes до 64 MiB, BUILD до 2 MiB. Это отказы
  по размеру, не полноценное управление памятью; все лимиты не квалифицированы
  нагрузкой. Исполненные performance данные относятся к 1 000 файлам.
- Producer предполагает кооперативный стабильный workspace. Он проверяет size/mtime
  до/после ingest, но не предоставляет атомарный OS snapshot конкурентных edits.
  Consumer не исполняет заново Starlark: он восстанавливает сохраненные native values.
- Encoded closure сохраняет транзитивные зависимости; поздняя операция загружает
  используемые поля. Проверка всех неиспользуемых descendants на коррупцию и
  универсальная функция introspection не заявлены.
- Нет hard memory/ByteBudget proof, n=миллионы для этого Rust графа, scheduler,
  полного telemetry collector, syscall confinement, power-loss или network-FS
  qualification. GC тесты конечные, не исчерпывающий перебор interleavings.
- Нет matched performance baseline против Bazel. Bazel использован как semantic
  oracle; из приведенных цифр не следует ускорение сборки относительно Bazel.
- macOS/ARM отложены по указанию владельца. Старые G0–G6 не понижены.

## Воспроизведение и аудит

[Инструкция запуска](REPLAY.md), [протокол](PROTOCOL.md),
[общий append-only журнал](../activity/actions.jsonl),
[Windows subprocess receipts](results/windows-bench-v1/commands.jsonl),
[WSL subprocess receipts](results/wsl-bench-v1/commands.jsonl).
Каждый результат хранит source snapshots по hash. Сырые неудачные попытки сохранены.
Publication receipt вынесен из удостоверяемого commit: план следующей публикации
записывается в `research/activity/NATIVE_PUBLICATION_PLAN.json`, окончательный
commit/remote-head и команды push — в пользовательский output receipt.
