# P01: канонический страничный namespace до 10M записей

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

| Хост | Записей | Правка median ms | p95 ms | Peak RSS median MiB | Page accesses median | Matched edit median ms | Matched rebuild median ms | Rebuild/edit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| windows | 10,000 | 4.132 | 4.666 | 8.094 | 3.0 | 3.443 | 8.376 | 2.433× |
| wsl | 10,000 | 5.731 | 6.586 | 14.250 | 3.0 | 5.338 | 8.464 | 1.585× |
| windows | 1,000,000 | 5.181 | 9.825 | 8.352 | 5.0 | 4.965 | 514.154 | 103.552× |
| wsl | 1,000,000 | 6.535 | 7.389 | 14.500 | 5.0 | 6.107 | 358.335 | 58.672× |
| windows | 10,000,000 | 5.936 | 6.954 | 8.730 | 6.0 | 6.532 | 4627.983 | 708.499× |
| wsl | 10,000,000 | 6.838 | 8.809 | 14.750 | 6.0 | 6.560 | 3264.824 | 497.678× |

Это поддерживает использование структурного sharing для широкого дерева:
точечный путь не должен перечислять весь namespace. Контроль перестроения
создаёт те же канонические записи и требует той же durable CAS-публикации.
Сравнение не измеряет полноценную сборку, filesystem discovery или компилятор;
его нельзя переносить на скорость относительно Bazel. Исторический
[Bazel benchmark](../bazel-comparison/REPORT.md) имеет собственную область вывода.

## Границы и решения по порогам

| Хост | Flat worst p95 ms | ≤25 ms | 1M→10M page accesses | ≤3× | Depth1024 p95 ms | ≤25 ms |
| --- | --- | --- | --- | --- | --- | --- |
| windows | 9.825 | True | 1.200 | True | 877.586 | False |
| wsl | 8.809 | True | 1.200 | True | 623.934 | False |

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

| Хост | Entry scale | Records | Reachable | Unreachable | Unique live MiB | Pack/live | Owned/live |
| --- | --- | --- | --- | --- | --- | --- | --- |
| windows | 10000 | 32828 | 1899 | 30929 | 1.314 | 19.298 | 56.770 |
| windows | 1000000 | 65128 | 24664 | 40464 | 30.481 | 1.567 | 4.455 |
| windows | 10000000 | 183778 | 142774 | 41004 | 168.008 | 1.104 | 2.060 |
| wsl | 10000 | 32828 | 1899 | 30929 | 1.314 | 19.298 | 56.770 |
| wsl | 1000000 | 65128 | 24664 | 40464 | 30.481 | 1.567 | 4.455 |
| wsl | 10000000 | 183778 | 142774 | 41004 | 168.008 | 1.104 | 2.060 |

Большие EditBatch в n3 применяют ключи последовательно. Это создаёт множество
промежуточных ветвей: при flush они попадают в CAS, хотя финальный snapshot их
не использует. Например, stress-изменение всех10k entries может оставить
десятки тысяч недостижимых записей до GC. Сильный amplification в таблице нельзя
скрывать отношением pack/all-catalogue=1. Для следующего кандидата нужны coalesced
batch updates и отдельная проверка GC/compaction cost; n3 не фиксируется как
окончательный формат или bulk-update implementation.

Отдельный fresh10M store содержит ровно100 сохраняемых roots (initial+99 sparse
edits), без stress-корней. Проверены каждый старый снимок и все entries последнего.
Следующая таблица проверяет sharing-target<2× в области реально выделенных
extents принадлежащих CAS файлов. Windows использует FileStandardInfo AllocationSize,
WSL — st_blocks×512. Включены SQLite, packs, policy/lock files; исключены глобальные
FS metadata/journal, SSD write amplification и host allocation WSL VHDX.

| Хост | Roots | Records | Unreachable | Unique live MiB | Logical/live | Allocated/live | <2× extents |
| --- | --- | --- | --- | --- | --- | --- | --- |
| windows | 100 | 111905 | 0 | 144.280 | 1.331 | 1.331 | True |
| wsl | 100 | 111905 | 0 | 144.280 | 1.331 | 1.331 | True |

## Полная таблица измерений

Все значения wall в ms; память в MiB. Подробнее CPU, Rust allocation peak,
pack reads, pending/stack peaks и распределения: [summary.json](summary.json).

| Host | Scale/depth | Operation | n | Native median | Native p95 | Process median | RSS median | RSS max | Page accesses | Staged bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| windows | 1 | depth-edit | 5 | 3.287 | 3.363 | 10.371 | 7.883 | 7.883 | 1 | 168 |
| windows | 16 | depth-edit | 5 | 2.996 | 3.230 | 9.730 | 7.883 | 7.906 | 1 | 498 |
| windows | 128 | depth-edit | 5 | 3.839 | 4.305 | 10.450 | 8.062 | 8.090 | 1 | 17186 |
| windows | 1024 | depth-edit | 5 | 859.693 | 877.586 | 867.404 | 15.574 | 16.086 | 13665 | 2175762 |
| windows | 10000 | edit-1 | 100 | 4.132 | 4.666 | 11.288 | 8.094 | 8.223 | 3.0 | 2494.5 |
| windows | 10000 | edit-10 | 5 | 8.272 | 9.500 | 15.516 | 9.102 | 9.238 | 30 | 24315 |
| windows | 10000 | edit-100 | 5 | 41.350 | 47.341 | 49.724 | 11.336 | 12.422 | 300 | 242985 |
| windows | 10000 | edit-10000 | 1 | 6399.667 | 6399.667 | 6407.156 | 26.930 | 26.930 | 30000 | 24875747 |
| windows | 10000 | full-rebuild-1 | 5 | 7.143 | 7.258 | 14.116 | 9.176 | 9.320 | 0 | 151018 |
| windows | 10000 | initial | 1 | 8.611 | 8.611 | 15.320 | 9.578 | 9.578 | 0 | 150957 |
| windows | 10000 | matched-edit | 5 | 3.443 | 3.691 | 10.314 | 7.949 | 7.969 | 3 | 2496 |
| windows | 10000 | matched-rebuild | 5 | 8.376 | 8.556 | 14.880 | 9.133 | 9.184 | 0 | 151019 |
| windows | 10000 | ordinal-1024 | 5 | 12.539 | 12.591 | 19.293 | 9.770 | 9.895 | 111 | 0 |
| windows | 10000 | ordinal-128 | 5 | 6.076 | 6.135 | 12.079 | 8.125 | 8.195 | 111 | 0 |
| windows | 10000 | ordinal-32 | 5 | 5.407 | 5.526 | 11.288 | 7.891 | 8.105 | 111 | 0 |
| windows | 10000 | seek-1024 | 5 | 9.231 | 9.349 | 15.896 | 9.570 | 9.707 | 14 | 0 |
| windows | 10000 | seek-128 | 5 | 2.484 | 2.618 | 8.508 | 7.934 | 7.945 | 4 | 0 |
| windows | 10000 | seek-32 | 5 | 1.664 | 1.732 | 7.513 | 7.750 | 7.766 | 3 | 0 |
| windows | 1000000 | edit-1 | 100 | 5.181 | 9.825 | 12.639 | 8.352 | 8.477 | 5.0 | 3386.5 |
| windows | 1000000 | edit-10 | 5 | 16.016 | 16.682 | 25.683 | 10.500 | 10.660 | 50 | 33235 |
| windows | 1000000 | edit-100 | 5 | 103.678 | 126.108 | 112.197 | 17.016 | 18.039 | 500 | 331865 |
| windows | 1000000 | edit-10000 | 1 | 11580.635 | 11580.635 | 11588.379 | 26.855 | 26.855 | 50000 | 32876939 |
| windows | 1000000 | full-rebuild-1 | 5 | 514.693 | 519.587 | 523.686 | 10.828 | 11.105 | 0 | 15090974 |
| windows | 1000000 | initial | 1 | 1015.246 | 1015.246 | 1022.892 | 15.395 | 15.395 | 0 | 15090913 |
| windows | 1000000 | matched-edit | 5 | 4.965 | 5.396 | 11.890 | 8.355 | 8.484 | 5 | 3388 |
| windows | 1000000 | matched-rebuild | 5 | 514.154 | 522.090 | 521.564 | 10.922 | 10.961 | 0 | 15090975 |
| windows | 1000000 | ordinal-1024 | 5 | 360.316 | 361.411 | 367.692 | 11.277 | 11.637 | 11111 | 0 |
| windows | 1000000 | ordinal-128 | 5 | 353.247 | 354.389 | 359.911 | 9.477 | 9.715 | 11111 | 0 |
| windows | 1000000 | ordinal-32 | 5 | 353.576 | 354.029 | 360.370 | 9.484 | 9.734 | 11111 | 0 |
| windows | 1000000 | seek-1024 | 5 | 9.318 | 9.726 | 15.955 | 9.641 | 9.672 | 16 | 0 |
| windows | 1000000 | seek-128 | 5 | 2.627 | 2.693 | 8.959 | 7.949 | 7.953 | 6 | 0 |
| windows | 1000000 | seek-32 | 5 | 1.828 | 1.930 | 7.729 | 7.738 | 7.746 | 5 | 0 |
| windows | 10000000 | edit-1 | 100 | 5.936 | 6.954 | 13.589 | 8.730 | 8.773 | 6.0 | 3829.5 |
| windows | 10000000 | edit-10 | 5 | 22.407 | 23.457 | 30.380 | 11.961 | 12.152 | 60 | 37665 |
| windows | 10000000 | edit-100 | 5 | 169.834 | 171.113 | 178.432 | 18.477 | 18.574 | 600 | 376165 |
| windows | 10000000 | edit-10000 | 1 | 15860.461 | 15860.461 | 15868.104 | 26.898 | 26.898 | 60000 | 37316219 |
| windows | 10000000 | full-rebuild-1 | 5 | 4723.193 | 6940.374 | 4730.923 | 18.625 | 18.707 | 0 | 150908752 |
| windows | 10000000 | history-edit | 1000 | 6.259 | 7.795 | 13.990 | 8.754 | 8.918 | 6.0 | 3833.0 |
| windows | 10000000 | initial | 1 | 15458.199 | 15458.199 | 15465.969 | 19.863 | 19.863 | 0 | 150908691 |
| windows | 10000000 | isolated-edit | 99 | 5.492 | 6.077 | 12.300 | 8.668 | 8.809 | 6 | 3833 |
| windows | 10000000 | isolated-initial | 1 | 15656.630 | 15656.630 | 15663.739 | 19.887 | 19.887 | 0 | 150908691 |
| windows | 10000000 | matched-edit | 5 | 6.532 | 7.191 | 14.072 | 8.629 | 8.742 | 6 | 3831 |
| windows | 10000000 | matched-rebuild | 5 | 4627.983 | 4667.002 | 4635.281 | 18.527 | 18.562 | 0 | 150908753 |
| windows | 10000000 | ordinal-1024 | 5 | 3628.113 | 3638.799 | 3636.475 | 19.055 | 19.094 | 111111 | 0 |
| windows | 10000000 | ordinal-128 | 5 | 3604.249 | 3611.476 | 3612.182 | 16.887 | 16.941 | 111111 | 0 |
| windows | 10000000 | ordinal-32 | 5 | 3601.768 | 3630.536 | 3607.908 | 16.848 | 16.879 | 111111 | 0 |
| windows | 10000000 | seek-1024 | 5 | 9.466 | 9.700 | 16.569 | 9.695 | 9.789 | 17 | 0 |
| windows | 10000000 | seek-128 | 5 | 2.697 | 4.753 | 8.783 | 7.953 | 7.973 | 7 | 0 |
| windows | 10000000 | seek-32 | 5 | 2.075 | 3.017 | 8.296 | 7.742 | 7.762 | 6 | 0 |
| wsl | 1 | depth-edit | 5 | 5.088 | 5.157 | 7.583 | 14.000 | 14.000 | 1 | 168 |
| wsl | 16 | depth-edit | 5 | 5.080 | 5.411 | 7.563 | 13.750 | 14.000 | 1 | 498 |
| wsl | 128 | depth-edit | 5 | 5.764 | 5.854 | 8.224 | 14.250 | 14.250 | 1 | 17186 |
| wsl | 1024 | depth-edit | 5 | 619.225 | 623.934 | 622.099 | 20.848 | 21.297 | 13665 | 2175762 |
| wsl | 10000 | edit-1 | 100 | 5.731 | 6.586 | 8.365 | 14.250 | 14.250 | 3.0 | 2494.5 |
| wsl | 10000 | edit-10 | 5 | 7.935 | 8.481 | 10.623 | 14.750 | 15.250 | 30 | 24315 |
| wsl | 10000 | edit-100 | 5 | 40.126 | 41.961 | 42.839 | 17.000 | 18.000 | 300 | 242985 |
| wsl | 10000 | edit-10000 | 1 | 4135.770 | 4135.770 | 4140.825 | 31.562 | 31.562 | 30000 | 24875747 |
| wsl | 10000 | full-rebuild-1 | 5 | 4.396 | 5.119 | 7.059 | 15.000 | 15.250 | 0 | 151018 |
| wsl | 10000 | initial | 1 | 9.487 | 9.487 | 12.070 | 15.500 | 15.500 | 0 | 150957 |
| wsl | 10000 | matched-edit | 5 | 5.338 | 5.725 | 7.820 | 14.000 | 14.000 | 3 | 2496 |
| wsl | 10000 | matched-rebuild | 5 | 8.464 | 8.548 | 10.947 | 15.000 | 15.000 | 0 | 151019 |
| wsl | 10000 | ordinal-1024 | 5 | 8.292 | 8.814 | 11.537 | 15.750 | 16.000 | 111 | 0 |
| wsl | 10000 | ordinal-128 | 5 | 4.174 | 4.380 | 7.015 | 14.250 | 14.500 | 111 | 0 |
| wsl | 10000 | ordinal-32 | 5 | 3.753 | 4.016 | 6.534 | 14.000 | 14.250 | 111 | 0 |
| wsl | 10000 | seek-1024 | 5 | 5.709 | 6.290 | 9.100 | 15.500 | 15.750 | 14 | 0 |
| wsl | 10000 | seek-128 | 5 | 1.376 | 2.058 | 4.143 | 14.000 | 14.000 | 4 | 0 |
| wsl | 10000 | seek-32 | 5 | 1.020 | 1.106 | 3.755 | 13.750 | 13.750 | 3 | 0 |
| wsl | 1000000 | edit-1 | 100 | 6.535 | 7.389 | 9.668 | 14.500 | 14.500 | 5.0 | 3386.5 |
| wsl | 1000000 | edit-10 | 5 | 11.793 | 12.448 | 14.789 | 16.250 | 16.500 | 50 | 33235 |
| wsl | 1000000 | edit-100 | 5 | 75.102 | 76.057 | 78.226 | 22.000 | 23.250 | 500 | 331865 |
| wsl | 1000000 | edit-10000 | 1 | 7198.094 | 7198.094 | 7203.214 | 31.562 | 31.562 | 50000 | 32876939 |
| wsl | 1000000 | full-rebuild-1 | 5 | 340.199 | 359.623 | 343.647 | 16.500 | 16.750 | 0 | 15090974 |
| wsl | 1000000 | initial | 1 | 921.331 | 921.331 | 924.558 | 20.750 | 20.750 | 0 | 15090913 |
| wsl | 1000000 | matched-edit | 5 | 6.107 | 6.467 | 9.070 | 14.500 | 14.500 | 5 | 3388 |
| wsl | 1000000 | matched-rebuild | 5 | 358.335 | 359.356 | 361.340 | 16.500 | 16.750 | 0 | 15090975 |
| wsl | 1000000 | ordinal-1024 | 5 | 292.716 | 293.705 | 296.639 | 17.000 | 17.000 | 11111 | 0 |
| wsl | 1000000 | ordinal-128 | 5 | 285.818 | 303.456 | 289.079 | 15.500 | 15.500 | 11111 | 0 |
| wsl | 1000000 | ordinal-32 | 5 | 287.893 | 306.615 | 291.412 | 15.250 | 15.250 | 11111 | 0 |
| wsl | 1000000 | seek-1024 | 5 | 5.959 | 6.076 | 9.627 | 15.500 | 15.750 | 16 | 0 |
| wsl | 1000000 | seek-128 | 5 | 1.587 | 1.863 | 4.811 | 14.000 | 14.250 | 6 | 0 |
| wsl | 1000000 | seek-32 | 5 | 1.175 | 1.216 | 4.384 | 13.750 | 14.000 | 5 | 0 |
| wsl | 10000000 | edit-1 | 100 | 6.838 | 8.809 | 10.032 | 14.750 | 14.750 | 6.0 | 3829.5 |
| wsl | 10000000 | edit-10 | 5 | 15.631 | 16.952 | 18.857 | 17.500 | 17.750 | 60 | 37665 |
| wsl | 10000000 | edit-100 | 5 | 101.828 | 104.646 | 105.008 | 23.750 | 23.750 | 600 | 376165 |
| wsl | 10000000 | edit-10000 | 1 | 9535.408 | 9535.408 | 9539.198 | 31.059 | 31.059 | 60000 | 37316219 |
| wsl | 10000000 | full-rebuild-1 | 5 | 3248.929 | 3267.777 | 3252.306 | 23.750 | 23.750 | 0 | 150908752 |
| wsl | 10000000 | history-edit | 1000 | 6.980 | 7.776 | 10.214 | 14.750 | 14.750 | 6.0 | 3833.0 |
| wsl | 10000000 | initial | 1 | 11238.236 | 11238.236 | 11241.496 | 24.000 | 24.000 | 0 | 150908691 |
| wsl | 10000000 | isolated-edit | 99 | 6.049 | 6.353 | 8.614 | 14.750 | 14.750 | 6 | 3833 |
| wsl | 10000000 | isolated-initial | 1 | 11504.836 | 11504.836 | 11507.716 | 24.000 | 24.000 | 0 | 150908691 |
| wsl | 10000000 | matched-edit | 5 | 6.560 | 8.264 | 9.710 | 14.750 | 14.750 | 6 | 3831 |
| wsl | 10000000 | matched-rebuild | 5 | 3264.824 | 3273.156 | 3267.651 | 23.500 | 23.750 | 0 | 150908753 |
| wsl | 10000000 | ordinal-1024 | 5 | 2914.906 | 2959.549 | 2918.385 | 23.750 | 24.000 | 111111 | 0 |
| wsl | 10000000 | ordinal-128 | 5 | 2928.745 | 2971.898 | 2931.883 | 22.250 | 22.250 | 111111 | 0 |
| wsl | 10000000 | ordinal-32 | 5 | 2913.576 | 2966.841 | 2916.751 | 22.000 | 22.000 | 111111 | 0 |
| wsl | 10000000 | seek-1024 | 5 | 5.995 | 6.303 | 9.521 | 15.750 | 15.750 | 17 | 0 |
| wsl | 10000000 | seek-128 | 5 | 1.651 | 1.810 | 4.804 | 14.000 | 14.250 | 7 | 0 |
| wsl | 10000000 | seek-32 | 5 | 1.145 | 1.263 | 4.452 | 13.750 | 14.000 | 6 | 0 |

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
