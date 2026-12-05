"""Render the audited allocator observations; no statistical speedup inference."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
s=json.loads((HERE/"results/summary.json").read_text(encoding="utf-8"))
assert s["qualification"]=="FINITE_RUST_ALLOCATION_TRAFFIC_BOUND_PASS"
w=s["hosts"]["windows"];large=w["graphs"][1]
table="\n".join(f'| {kind} | {f["loads"]} | {f["allocation_probe"]["requested_bytes"]:,} | {f["allocation_probe"]["max_requested_bytes"]:,} | {f["allocation_probe"]["max_reservation_fraction"]:.4%} |' for kind,f in sorted(large["families"].items()))
report=f'''# Фактические запросы аллокатора и масштаб native slice

Дата: 2026-12-05. Ветка: `poc/m0-benchmarks-20261205`. Продолжение
[исходного исследования P00–P16](../REPORT.md),
[нативного filegroup slice](../slice/REPORT.md) и
[ByteBudget/O3 кампании](../accounting/REPORT.md).

**Результат:** измеренные запросы Rust-аллокатора при чтении и декодировании
уложились в предварительный резерв во всех проверенных случаях на Windows и WSL.
Граф из 5 000 исходников совпал с Bazel при лимите домена 64 МиБ. При 8 МиБ
его контекст отклоняется до чтения payload: формула резерва слишком консервативна
для этого масштаба. Это конечная проверка модели памяти; **полный M0 не закрыт**.

## Что реализовано

Опциональный Cargo feature `allocation-probe` подключает тонкую обертку над
`System`. Она передает указатели, размеры и выравнивание без изменений и считает
успешные `alloc`, `alloc_zeroed` и полные новые размеры `realloc`. В обработчиках
нет журналирования, блокировок, форматирования или выделений памяти. Счетчики
находятся в TLS; вложенный измерительный scope отклоняется, перенос scope между
потоками запрещен типом. Переполнение отмечается и вызывает отказ проверки.

Измеряется **сумма запрошенных байтов за загрузку**, включая уже освобожденные
временные буферы и все шаги роста векторов. Поэтому это консервативная верхняя
оценка одновременно живых новых Rust-буферов, а не точный пик живой кучи, RSS
или память внутри системного аллокатора. Scope начинается после admission,
перед извлечением SQL payload; включает Rust-обертки запроса, проверку хеша,
serde scratch, staging и `Box<Data>`; завершается до управляющих объектов
ByteBudget и кеша. Сохраненный объект остается под своим lease.

Обычная сборка не содержит этого измерителя и проверки allocation traffic.
В обеих сборках Box теперь создается до уменьшения staging-резерва; census
публикует отчет об освобождении памяти и при ошибке. Проверки после загрузки
диагностические: они не заменяют предварительное ограничение произвольного
неизвестного декодера. Оптимизатор вправе удалять или объединять аллокации;
выводы относятся к зафиксированному бинарнику.
[Контракт GlobalAlloc](https://doc.rust-lang.org/std/alloc/trait.GlobalAlloc.html),
[контракт TLS](https://doc.rust-lang.org/std/thread/struct.LocalKey.html).

Сохранены пользовательские настройки: Rust O3, fat LTO, один codegen unit,
`target-cpu=native`, без incremental/debuginfo, `panic=abort`; C-код —
MSVC `/O2 /Ob3 /arch:AVX2` и GCC `-O3 -march=native -mtune=native`.
Rust 1.94.0 / LLVM 21.1.8, Bazel 9.3.3; Linux использует ранее описанный обход
ошибки форматирования `dead_code` diagnostic. Unit harness использует unwind,
а реальные CLI-проверки выполнены на бинарниках с abort. Это настройки для
данного CPU, без заявления о глобально лучших флагах, PGO или cross-language LTO.

## Проверки и исходные данные

На каждой ОС прошли 7 unit-тестов обычной сборки и 11 диагностической.
Четыре новых теста проверяют forwarding/alignment/zeroing/realloc и учет уже
освобожденных запросов, вложенные scope и cleanup, изоляцию потоков, переполнение.
Нативные исходники в этих unit-прогонах совпадают с опубликованными.

На каждой ОС прошли по 35 групп для обычной и диагностической сборок:
**140 финальных групп** суммарно. Это исходные 21 группы и 14 accounting-групп:
реальный ordered provider oracle для 8 целей, source quarantine/API gate,
ошибки integrity/output, отказ admission, eviction, полная перепись семейств,
удержание декодированных данных при 4 producers и 8 GC, убийство одного
владельца с сохранением другого и сборка всего rootless-графа после release.
Повторные промежуточные прогоны не увеличивают число уникальных групп.

Финальные данные: [Windows normal](results/windows-normal-check-v3/check.json),
[Windows probe](results/windows-probe-check-v4/check.json),
[WSL normal](results/wsl-normal-check-v3/check.json),
[WSL probe](results/wsl-probe-check-v4/check.json),
[Windows units](results/windows-units-v1/unit.json),
[WSL units](results/wsl-units-v1/unit.json).

Каждая ОС проверила еще **38 форм записей**: 30 размеров вектора пустых строк
около границ роста от 0 до 10 000 элементов; escaped Unicode; source map на
10 000 записей; raw blob 16 МиБ; 10 000 refs; незавершенный JSON после выделения
буфера; неверный тип элемента; неверные refs; поврежденный хеш. Четыре последних
случая должны завершаться ошибкой. Все они корректно отклонены и возвращают
`after_drop.used=0`. Это тесты декодера, не 38 валидных Bazel-графов.

## Графы 1 000 и 5 000 исходников

Для каждого масштаба отдельно получен настоящий Bazel oracle; после публикации
нативного store исходный путь workspace переименован. Сверены ordered provider
и SHA-256 каждого материализованного файла. На 5 000 исходниках восстановлено
10 000 файлов. Все 11 семейств записей прошли отдельный census.

Следующие величины совпали на обеих ОС; это байты, не МБ:

| Исходников | Уникальных записей | Резерв context | Запрошено аллокатором для context | Сохраненный context | Пик зарезервированного домена при consume |
|---:|---:|---:|---:|---:|---:|
| 1 000 | 2 081 | 5 917 436 | 335 799 | 131 440 | 5 921 215 |
| 5 000 | 10 361 | 29 517 436 | 1 971 927 | 803 504 | 29 521 215 |

При 5 000 исходниках формула `64*data_len + 4*refs_len + 4096` дает резерв
почти в 15 раз больше наблюдаемой суммы запросов для context. Попытка с 8 МиБ
завершается постоянной ошибкой `request exceeds byte-domain limit` после двух
других загрузок, без чтения context payload; `used=0`, durable leases=0.
Счетчик `denied` здесь равен нулю: он считает временное исчерпание свободного
кредита, а не запросы, превышающие целиком весь лимит.

С 64 МиБ потребитель завершает работу; использованный им пик резерва составляет
28,15 МиБ. Это не измерение общей памяти процесса. Target кеша 128 КиБ остается
мягкой целью; живые закрепленные записи могут его превышать.

Сырые данные и команды: [Windows study](results/windows-study-v2/result.json),
[WSL study](results/wsl-study-v2/result.json), [производная сводка](results/summary.json).
Во всех записях census и synthetic cases измеренный traffic меньше резерва.
Самый близкий к границе случай — blob 16 МиБ: **16 777 426** запрошенных байтов
при резерве **16 781 320**, запас **3 894 байта** (99,9768% резерва).
Для 4 097 пустых строк traffic 405 622 байта, сохраненная емкость 196 752;
разница показывает, почему одного конечного размера недостаточно для проверки
временных аллокаций. Полные значения по семействам — в [ledger](CLOSURE.md).

## Найденные ошибки и сохраненные неудачные попытки

| Попытка | Причина | Исправление и доказательство |
|---|---|---|
| [Windows probe v1](results/windows-probe-check-v1/failure.txt) | Стенд ожидал stdout/завершение до чтения stderr; диагностическая ошибка на 4 302 байта заполнила канал | Параллельное чтение stderr. Повтор исходной команды с communicate подтвердил штатный native exit 1 и нулевой кредит |
| [Windows probe v2](results/windows-probe-check-v2/failure.txt) | В held-consumer сборщик ожидал exit до чтения большого итогового JSON | `communicate` читает stdout во время ожидания. После убийства сохраняются сырые частичные данные без попытки разобрать их как полный JSON |
| [Windows study v1](results/windows-study-v1/failure.txt), [WSL study v1](results/wsl-study-v1/failure.txt) | Стенд ошибочно ожидал счетчик временного отказа при запросе больше всего лимита | Проверяется постоянный отказ, точная формула, отсутствие чтения context и нулевые leases; native budget не изменялся |

Два отдельных теста на сообщения 128 КиБ и детерминированное убийство автора
незавершенного JSON проходят на обеих ОС. [Windows observer receipts](results/windows-observer-v3/commands.jsonl),
[WSL observer receipts](results/wsl-observer-v3/commands.jsonl).
Все ранние receipts и source snapshots сохранены без переписывания.
Unit snapshots содержат раннюю версию observer harness; нативный код финальный,
а финальный harness отдельно покрыт regressions и полными группами выше.

## Что следует из результатов

Формула покрыла фактические запросы в проверенной выборке и выбранной сборке.
Она одновременно создает измеримый барьер масштабирования: контекст всего
workspace требует большой разовый резерв. Следующий кандидат — проекция или
разбиение context, либо отдельно доказанный более точный декодерный резерв.
Просто уменьшать коэффициент по нескольким успешным замерам преждевременно.

SQLite C memory/cache, allocator metadata/internal realloc overlap, ранее
существовавшие объекты, другие потоки, управляющие Arc/lease/path/diagnostic
объекты, стеки, exact gateway и producer/Starlark runtime остаются вне этого
измерения. Общего лимита процесса/работников, полноценного scheduler и общего
Starlark closure restoration эта работа не реализует. 5 000 исходников — конечный
нативный масштаб; прежний миллионный SQL diagnostic не становится от этого
миллионным нативным графом. Mac/ARM отложены по указанию владельца; G0–G6 открыты.

Это диагностическая кампания, не новый benchmark скорости: измеритель добавляет
работу, часть проверок/сборок и двух ОС выполнялась параллельно на одном компьютере.
Сырые wall/CPU/RSS оставлены для воспроизводимости, без выводов об ускорении.
Предыдущие 120 измеренных consumer-запусков и их скромный эффект O3 остаются
историческими результатами предыдущего исходного кода.

[Протокол до реализации](PROTOCOL.md), [воспроизведение](REPLAY.md),
[проверяющий скрипт](verify.py), [журнал каждого действия](../activity/actions.jsonl),
[адаптированный RFC](../../docs/architecture/RFC-001.md).
'''
(HERE/"REPORT.md").write_text(report,encoding="utf-8",newline="\n")
ledger=f'''# Allocator-observed decoder ledger

Extends the [owned decoded ledger](../accounting/CLOSURE.md). Domain: successful
Rust allocation requests inside each admitted synchronous load, through Box<Data>.
All successful realloc new sizes count in full; freed requests remain in the sum.
This is allocation traffic, not a simultaneous live peak or total process heap.

The table is the unique-record census of the 5,000-source graph on Windows.
WSL has the same cardinalities and context/blob/module observations; configuration
string lengths differ. Per-host values are retained in [summary](results/summary.json).

| Family | Records | Total requested bytes across loads | Largest load traffic | Largest traffic/reservation |
|---|---:|---:|---:|---:|
{table}

Totals across loads are not simultaneous residency. The per-load gate is
`traffic <= reserved`; retained capacity still has its own existing charge check.
Failed decode/integrity attempts retain traffic metrics and cleanup receipts.
The 16MiB synthetic raw blob is outside this census and leaves 3,894 bytes of
reservation slack. Synthetic refs test integrity parsing, not closure completeness.

Uncovered: allocator metadata and internal temporary memory, SQLite C allocations,
pre-existing buffers, work on other threads, cache/lease control, paths/diagnostics,
stacks, exact gateway and producer/runtime. TLS does not propagate to spawned work.
The allocator wrapper adds no pointer headers, and forwards layouts unchanged.
It is a diagnostic feature; ordinary O3 binaries do not install it.

Evidence: [Windows](results/windows-study-v2/result.json),
[WSL](results/wsl-study-v2/result.json), [protocol](PROTOCOL.md), [report](REPORT.md).
'''
(HERE/"CLOSURE.md").write_text(ledger,encoding="utf-8",newline="\n")
print(json.dumps({"written":["REPORT.md","CLOSURE.md"],"qualification":s["qualification"]}))
