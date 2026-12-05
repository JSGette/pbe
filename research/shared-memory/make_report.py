"""Render the audited shared-domain report, preserving failures and scope."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
data=json.loads((HERE/"results/summary.json").read_text(encoding="utf-8"))
def mib(v):return f"{v/1048576:.3f}"
def sec(v):return f"{v/1e9:.3f}"
text="""# Общий бюджет Rust-записей и SQLite

Дата: 2026-12-05. Проверено на Windows x86_64/NTFS и WSL2 x86_64/ext4. Добавлен opt-in режим с общей ByteBudget authority и фиксированными долями для decoded records/staging и SQLite heap. Producer/store schema не меняются. Это бюджет двух учитываемых доменов одного consumer-процесса; остальные расходы процесса и совокупность workers остаются за его пределами.

## Реальные графы и границы памяти

Все результаты файлов и порядок provider проверены по ранее полученным фактическим Bazel 9.3.3 oracle receipts. Графы перенесены в отдельные SQLite backup fixtures; исходные store и manifests сохранены. В этих diagnostic-прогонах включен allocator probe, который проверяет модель зарезервированной Rust-памяти.

| ОС | Исходники | Общая емкость, МиБ | Record cap, МиБ | SQLite cap, МиБ | Record peak, МиБ | SQLite peak, МиБ | Сумма пиков, МиБ |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
for host,value in data["hosts"].items():
    for graph in value["graphs"]:
        a=graph["shared_memory"];r=a["records_after_close"]
        text+=f'| {host} | {graph["files"]} | {mib(a["root_before_release"]["limit"])} | {mib(r["limit"])} | {mib(a["sqlite_limit"])} | {mib(r["peak"])} | {mib(a["sqlite_peak"])} | {mib(r["peak"]+a["sqlite_peak"])} |\n'
text+="""
Сумма независимых пиков — консервативная верхняя граница учитываемых доменов, не измеренный одновременный пик и не RSS. Record peak включает консервативную staging reservation, а не только фактический heap. Root peak показывает зарезервированные доли и закономерно совпадает с их суммой. После закрытия текущие значения record/SQLite/root равны нулю, прежний hard heap limit восстановлен.

## Более тесная доля SQLite

Дополнительно заранее объявлен 10k-вариант: total=10MiB, records=8MiB, SQLite=2MiB. Он исследовательский: допустимы только проверенный результат или диагностированный SQLITE_NOMEM с освобождением ресурсов; лимиты не подгоняются после прогона.

| ОС | Exit code | SQLite peak, МиБ | Record peak, МиБ |
|---|---:|---:|---:|
"""
for host,value in data["hosts"].items():
    a=value["tight_split_shared"]
    text+=f'| {host} | {value["tight_split_exit_code"]} | {mib(a["sqlite_peak"])} | {mib(a["records_after_close"]["peak"])} |\n'
text+="""
## Ошибка первой версии и исправление

V1 успешно завершила 1k, но на обеих ОС получила SQLITE_NOMEM на 5k: connection cache target оставался 8MiB при hard cap SQLite 4MiB. Память не превысила cap и вернулась к нулю. Это сохраненный отрицательный результат, не исключенный прогон.

В зарегистрированном до исправления [дополнении](CACHE-AMENDMENT.md) задан cache target = четверть SQLite partition с проверкой примененного PRAGMA. Сами total/record/SQLite лимиты исходной матрицы сохранены. Cache target — рекомендация замещения страниц; hard heap limit — отдельный механизм отказа аллокаций. Исправление проверено в новых v2 директориях, после пересборки и повтора всей матрицы.

## Корректность и восстановление

- 13 normal и 17 probe unit tests на каждой ОС. Включены переполнение/недопустимые доли и сохранение родительского резерва до последнего живого child owner.
- 210 итоговых black-box групп: 35 legacy normal + 35 joint projected normal + 35 joint projected probe на каждой ОС. Сохранены oracle, exact gateway, source trap, eviction, corruption/error cleanup, 4 producers/8 collectors и kill/recovery.
- 6 graph-прогонов с consume/census и полным output parity, 2 заранее объявленных tight-split прогона.
- 26 error/invalid cases: SQLite OOM при open и query, record denial, повреждение данных, ошибка output, неполные/переполненные/недопустимые флаги. Недопустимые аргументы отклоняются до создания DB. После OOM выполняются GC/lease recovery и повторная доставка 20 000 файлов из исходного графа.
- Raw stdout/stderr и source/binary/protocol hashes сохранены. Независимый аудитор сверяет исходные снимки, raw receipts, лимиты/освобождение и пересчитывает статистику. Ошибки v1 входят в аудит отдельно.

## Накладные расходы на 1k-графе

Медианы 10 чередующихся пар, один normal O3 executable на ОС. Оба режима используют projected records, record cap 8MiB и cache target records 128KiB. Joint добавляет SQLite cap 2MiB и root total 10MiB. Все 40 новых consumers проверяют одинаковые provider/file bytes. Windows и WSL запускались последовательно без параллельных сборок/тестов. Здесь нет allocator probe или непрерывного RSS polling.

| ОС | Legacy wall, с | Joint wall, с | Legacy CPU, с | Joint CPU, с | Legacy OS peak, МиБ | Joint OS peak, МиБ | Парное joint/legacy wall |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
for host,value in data["hosts"].items():
    t=value["timing"];a=t["legacy"];b=t["joint"]
    text+=f'| {host} | {sec(a["process_wall_ns"]["median"])} | {sec(b["process_wall_ns"]["median"])} | {sec(a["os_process_cpu_ns"]["median"])} | {sec(b["os_process_cpu_ns"]["median"])} | {mib(a["os_peak_rss_bytes_at_completion"]["median"])} | {mib(b["os_peak_rss_bytes_at_completion"]["median"])} | {t["paired_joint_over_legacy_wall"]["median"]:.3f}× |\n'
text+="\n| ОС | Legacy min–max wall, с | Joint min–max wall, с | Legacy SQLite peak, МиБ | Joint SQLite peak, МиБ |\n|---|---|---|---:|---:|\n"
for host,value in data["hosts"].items():
    t=value["timing"];a=t["legacy"];b=t["joint"]
    text+=f'| {host} | {sec(a["process_wall_ns"]["min"])}–{sec(a["process_wall_ns"]["max"])} | {sec(b["process_wall_ns"]["min"])}–{sec(b["process_wall_ns"]["max"])} | {mib(a["sqlite_peak"]["median"])} | {mib(b["sqlite_peak"]["median"])} |\n'
text+="""
Медианное wall-время практически не изменилось в этих парах, но Windows CPU вырос с 0,883 до 0,984 с (около 11,5%); в WSL медианы CPU совпали после округления. Синхронизация выходных файлов скрывает часть CPU-стоимости в общем времени; считать общий бюджет бесплатным нельзя.

При n=10 nearest-rank p95 совпадает с максимумом. Это описательная статистика одной машины. Изменены и shared-domain ownership, и SQLite cache policy; их расходы не изолированы друг от друга. Результат не является доказательством глобального ускорения. OS peak включает исключенные из domain accounting расходы и потому не обязан совпадать с общей зарезервированной емкостью. Длительности берутся из монотонных часов; UTC-метки журнала служат для привязки событий и не используются для вычисления времени. В study-receipts наблюдалось расхождение UTC-разности и монотонной длительности; причина коррекции часов не установлена.

Профиль сохранен: Rust 1.94.0, O3, fat LTO, codegen-units=1, native CPU, panic abort; C использует GCC O3/native либо MSVC O2/Ob3/AVX2. Unit harness допускает unwind. Полные команды/версии/флаги находятся в build receipts. PGO и оптимальность выбранной политики не заявляются.

## Остаточные ограничения

SQLite API настраивается до initialization в отдельном CLI-процессе, с включенным memory status и стандартным heap-backed page cache. Посторонние SQLite клиенты/альтернативные caches/embedded runtime не квалифицированы. [Условия SQLite hard limit](https://www.sqlite.org/c3ref/hard_heap_limit64.html) проверены при проектировании.

Резервы фиксированы: свободная доля SQLite не передается Rust и наоборот. Control/path/diagnostics, Arc/lease bookkeeping, lookup buffers до record admission, allocator metadata, producer/runtime/stacks, OS caches и агрегированный бюджет нескольких процессов остаются открытыми. Требуются общий учет этих владельцев, масштаб больше RAM и общий action/scheduler path. M0/G0–G6 не закрыты; Mac/ARM отложены.

## Материалы

- [Протокол](PROTOCOL.md), [cache amendment](CACHE-AMENDMENT.md), [closure](CLOSURE.md), [replay](REPLAY.md), [аудит](verify.py), [summary](results/summary.json).
- [Windows study v2](results/windows-study-v2/study.json), [WSL study v2](results/wsl-study-v2/study.json), [Windows пары](results/windows-pairs-v2/benchmark.json), [WSL пары](results/wsl-pairs-v2/benchmark.json).
- [Windows v1 failure](results/windows-study-v1/failure.txt), [WSL v1 failure](results/wsl-study-v1/failure.txt).
- [Предыдущее сравнение с Bazel](../bazel-comparison/REPORT.md), [проекция записей](../projection/REPORT.md), [RFC](../../docs/architecture/RFC-001.md), [журнал действий](../activity/actions.jsonl).
"""
(HERE/"REPORT.md").write_text(text,encoding="utf-8",newline="\n")
print(json.dumps({"status":"shared_memory_report_generated","audit_checks":data["audit_checks"]}))
