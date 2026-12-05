"""Render both reports from audited summaries, without changing raw receipts."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];BAZEL=ROOT/"research/bazel-comparison"
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def save(p,text):p.write_text(text,encoding="utf-8",newline="\n")
def mib(n):return f"{n/1048576:.2f}"
def sec(n):return f"{n/1e9:.3f}"
projection=load(HERE/"results/summary.json");bazel=load(BAZEL/"results/summary.json");wall=load(BAZEL/"results/wall-summary.json")
text="""# PBE и Bazel 9.3.3: производительность и память

Дата: 2026-12-05. Сравнение выполнено на Windows x86_64 / NTFS и Ubuntu WSL2 x86_64 / ext4 на одном физическом компьютере. 1 000 исходников, 256 000 байт исходного содержимого, 2 000 выходных файлов. Каждый файл записывается приватно и синхронизируется; порядок DefaultInfo и SHA-256 всех выходных файлов проверены после каждого запроса. Две серии: 80 пар / 160 измеренных запросов; все проверки результатов прошли.

Это сравнение конечного filegroup-сценария. В нем нет компиляции C++/Java, исполнения общего графа действий, remote execution или полной совместимости Bazel. PBE здесь — исследовательский producer/consumer с opt-in проекцией записей. M0 остается незавершенным; Mac/ARM отложены по решению владельца.

## Время и память

Медианы 10 наблюдений на строку. Память — медиана пиков суммы RSS/working set принадлежащих запросу процессов, с опросом каждые 10 мс. В Bazel включены клиент, JVM, дочерние процессы и Rust-помощник записи файлов. В повторном запросе учтена вся резидентная JVM, а не только прирост памяти. Это не размер JVM heap, не точная физическая RAM и не общий лимит PBE 8 МиБ.

| Система | Запрос | PBE, с | Bazel + доставка, с | PBE, МиБ | Bazel + доставка, МиБ | Медиана парных отношений времени Bazel/PBE |
|---|---|---:|---:|---:|---:|---:|
"""
for host,value in bazel["hosts"].items():
    for scenario,row in value["scenarios"].items():
        p=row["pbe"];b=row["bazel"]
        text+=f'| {host} | {scenario} | {sec(p["wall_ns"]["median"])} | {sec(b["wall_ns"]["median"])} | {mib(p["sampled_peak_rss_sum"]["median"])} | {mib(b["sampled_peak_rss_sum"]["median"])} | {row["paired_bazel_over_pbe_wall"]["median"]:.2f}× |\n'
text+="""
Cold: PBE создает новый SQLite store и новым процессом восстанавливает/записывает результат. Bazel выполняет batch build с новым output_base и затем доставляет файлы. Установленные инструменты прогреты; файловый кэш ОС не сбрасывался. Называть это холодным диском нельзя.

Warm: PBE запускает новый consumer ранее запечатанного store, оригинальный путь исходников недоступен. Bazel обращается к выделенному прогретому серверу, перепроверяет неизмененный workspace и затем доставляет файлы. Snapshot restoration и проверка рабочего дерева выполняют разную работу; сравнение не приписывает PBE проверку свежести, которой здесь нет.

## Разбивка времени и разброс

Медианы стадий не обязаны суммироваться в медиану полного запроса. Bazel filegroup сам по себе не копирует 2 000 файлов: отдельный Rust-помощник использует фактический экспортированный Bazel DefaultInfo, проверяет исходные SHA-256 и выполняет запись/sync с той же политикой приватных файлов и Unix permissions. Время помощника показано отдельно. Оно входит в основное сравнение доставки, но не является временем Bazel analysis.

| Система | Запрос | PBE producer, с | PBE consumer, с | Bazel build/export, с | Помощник доставки, с | PBE min–max, с | Bazel min–max, с |
|---|---|---:|---:|---:|---:|---|---|
"""
for host,value in bazel["hosts"].items():
    for scenario,row in value["scenarios"].items():
        p=row["pbe"];b=row["bazel"];ps=p["stage_wall_ns"];bs=b["stage_wall_ns"]
        text+=f'| {host} | {scenario} | {sec(ps[0]["median"]) if scenario=="cold" else "—"} | {sec(ps[-1]["median"])} | {sec(bs[0]["median"])} | {sec(bs[1]["median"])} | {sec(p["wall_ns"]["min"])}–{sec(p["wall_ns"]["max"])} | {sec(b["wall_ns"]["min"])}–{sec(b["wall_ns"]["max"])} |\n'
text+="\nПри n=10 nearest-rank p95 совпадает с максимумом. Это описательная статистика одной машины, без доверительных интервалов и межмашинного обобщения. Порядок PBE/Bazel чередовался; Windows и WSL измерялись последовательно без сборок и тестов одновременно.\n\n"
text+="| Система | JVM до warm, МиБ | JVM после warm, МиБ | CPU наблюдателя PBE cold/warm, мс | CPU наблюдателя Bazel cold/warm, мс |\n|---|---:|---:|---:|---:|\n"
for host,value in bazel["hosts"].items():
    c=value["scenarios"]["cold"];w=value["scenarios"]["warm"]
    text+=f'| {host} | {mib(w["bazel"]["server_rss_before"]["median"])} | {mib(w["bazel"]["server_rss_after"]["median"])} | {c["pbe"]["observer_cpu_ns"]["median"]/1e6:.1f} / {w["pbe"]["observer_cpu_ns"]["median"]/1e6:.1f} | {c["bazel"]["observer_cpu_ns"]["median"]/1e6:.1f} / {w["bazel"]["observer_cpu_ns"]["median"]/1e6:.1f} |\n'
text+="""
Сумма RSS может повторно считать общие страницы; опрос может пропустить короткий пик. Интервал — целевой, реальные timestamps находятся в трассах. Дисковые кэши и page cache ОС не входят. CPU наблюдателя не вычитается из wall. Ожидание subprocess с timeout на POSIX использует polling с задержкой до примерно 50 мс на стадию; приведено наблюдаемое время полного harness-запроса, включая запуск, ожидание завершения, малые расходы orchestration и переименование source path у cold PBE. При малых различиях такая погрешность существенна. CPU отделенных дочерних процессов не объявляется полным CPU запроса.

## Сборка, проверки и воспроизводимость

PBE и помощник: Rust 1.94.0, профиль perf, opt-level=3, fat LTO, codegen-units=1, target-cpu=native, panic=abort; native C — GCC `-O3 -march=native -mtune=native` в WSL и MSVC `/O2 /Ob3 /arch:AVX2` на Windows. MSVC не имеет эквивалентного `/O3`. Probe allocator выключен в измерениях. Официальный Bazel 9.3.3 используется как готовый release binary; его JVM не является объектом Rust-флагов. Полные команды/переменные сборки сохранены в журнале. Это выбранный оптимизированный профиль, а не доказанный глобальный максимум производительности; PGO не выполнялся.

До измерений на обеих системах проверены реальные Bazel provider/content parity, отказ помощника при неверном SHA-256 и наблюдение JVM. Warm PID запрошен у собственного output_base, проверен в memory trace и остановлен в finally; остановка подтверждена. Чужие серверы не затрагивались. Каждый запрос сопровождается сырыми stdout/stderr, командами, трассой памяти и хешами исходников/бинарников. Скрипт аудита независимо пересчитывает сумму RSS и пик из каждого sample и связывает итоговые строки с raw receipts.

Проверяемый вывод ограничен таблицами и сценарием: преимущество по старту JVM, свойства snapshot restoration, накладные расходы SQLite и доставка файлов не дают основания утверждать ускорение произвольной сборки Bazel. Для следующего сравнения нужны реально исполняемые действия, изменения входов, инкрементальные сценарии, большие графы и общий бюджет памяти.

## Материалы

- [Заранее зарегистрированный протокол](PROTOCOL.md), [harness](run.py), [аудит](verify.py), [сводные данные](results/summary.json).
- [Windows receipts](results/windows-v1/comparison.json), [Windows commands](results/windows-v1/commands.jsonl), [WSL receipts](results/wsl-v1/comparison.json), [WSL commands](results/wsl-v1/commands.jsonl).
- [Отчет по проекции и 10 000 исходников](../projection/REPORT.md), [memory closure](../projection/CLOSURE.md), [replay](../projection/REPLAY.md).
- [Полный журнал действий](../activity/actions.jsonl), [общий отчет P00–P16](../REPORT.md), [адаптированный RFC](../../docs/architecture/RFC-001.md).
"""
primary="""## Основное сравнение времени без сборщика памяти

После первоначальной серии выявлена существенная стоимость опроса процессов на Windows. По отдельно зарегистрированному [протоколу](WALL-PROTOCOL.md) выполнены еще 40 пар / 80 запросов без опроса RSS и без POSIX wait polling. Здесь приведено основное время; память — из предыдущей отдельной серии с теми же бинарниками и данными. Это не одновременные time/memory samples. Обе серии сохранены ниже, всего 160 проверенных запросов.

| Система | Запрос | PBE без observer, с | Bazel + доставка без observer, с | PBE RSS из отдельной серии, МиБ | Bazel RSS из отдельной серии, МиБ | Парное Bazel/PBE wall |
|---|---|---:|---:|---:|---:|---:|
"""
for host,value in wall["hosts"].items():
    for scenario,row in value["scenarios"].items():
        mem=bazel["hosts"][host]["scenarios"][scenario]
        primary+=f'| {host} | {scenario} | {sec(row["pbe"]["wall_ns"]["median"])} | {sec(row["bazel"]["wall_ns"]["median"])} | {mib(mem["pbe"]["sampled_peak_rss_sum"]["median"])} | {mib(mem["bazel"]["sampled_peak_rss_sum"]["median"])} | {row["paired_bazel_over_pbe_wall"]["median"]:.2f}× |\n'
primary+="\n| Система | Запрос | PBE producer, с | PBE consumer, с | Bazel build/export, с | Помощник, с | PBE min–max, с | Bazel min–max, с |\n|---|---|---:|---:|---:|---:|---|---|\n"
for host,value in wall["hosts"].items():
    for scenario,row in value["scenarios"].items():
        p=row["pbe"];b=row["bazel"];ps=p["stage_wall_ns"];bs=b["stage_wall_ns"]
        primary+=f'| {host} | {scenario} | {sec(ps[0]["median"]) if scenario=="cold" else "—"} | {sec(ps[-1]["median"])} | {sec(bs[0]["median"])} | {sec(bs[1]["median"])} | {sec(p["wall_ns"]["min"])}–{sec(p["wall_ns"]["max"])} | {sec(b["wall_ns"]["min"])}–{sec(b["wall_ns"]["max"])} |\n'
primary+="""
Холодный сценарий показывает преимущество PBE в этом конечном сценарии; в warm-сценарии времена близки, доставка файлов занимает основную часть запроса. Обе серии нужно оценивать с учетом разброса. Удаление observer, другая итерация и способ wait изменены вместе; разница между сериями не является чистой причинной оценкой накладных расходов sampling. Доверительные интервалы не заявляются.

[Observer-free raw Windows](results/windows-wall-v1/comparison.json), [WSL](results/wsl-wall-v1/comparison.json), [сводка](results/wall-summary.json), [harness](wall.py), [аудит](verify_wall.py).

"""
text=text.replace("## Время и память",primary+"## Исходная серия с наблюдением памяти",1)
save(BAZEL/"REPORT.md",text)
text="""# Проекция записей, типизированные depset и наблюдение SQLite

Дата: 2026-12-05. Windows x86_64 / NTFS и WSL2 x86_64 / ext4. Добавлен opt-in `--project-records`; полный decoder сохранен как контроль. Схема store и producer не изменены. Восстановление 10 000 исходников / 20 000 выходных файлов прошло на обеих системах в record-домене 8 МиБ. Это лимит определенного Rust-домена, не всего процесса.

## Выполненные проверки

- 11 normal и 15 probe unit tests на каждой ОС. Новые проверки: canonical refs, source-map строки/escapes, required/duplicate поля, формат ID, порядок и явный рост Vec.
- 280 black-box групп: 35 × full/projected × normal/probe × 2 ОС. Сохранены oracle, exact gateway, admission-before-payload, error cleanup, eviction, GC, 4 producers/8 collectors и kill/recovery.
- 6 graph-прогонов с настоящим Bazel oracle: 1k/5k/10k на каждой ОС. Полный контроль использует 64 МиБ, проектированный — 8 МиБ; выходы совпадают. Для 5k/10k full при 8 МиБ отклонен до context payload, leases освобождены.
- 39 специальных decoder fixtures на ОС: границы роста, 10k ID, Unicode/escaped и длинные строки, missing/duplicate поля, неверные ID, повреждение отброшенного source-map содержимого, неканонические refs. Все ожидаемые ошибки подтверждены, Rust charges и SQLite current после закрытия равны нулю.
- 10 чередующихся пар full/projected normal O3 на 1k-графе на ОС. Probe отсутствует в performance-прогонах.

## Память на реальных графах

Пик budget включает зарезервированный staging и живые учтенные объекты, поэтому не равен фактическому Rust heap. Context retained capacity включает Box<Data>; SQLite peak — отдельный счетчик, его нельзя складывать с независимым Rust peak как синхронные величины.

| ОС | Исходники | Record peak full, МиБ | Record peak projected, МиБ | Context retained full, байт | Context retained projected, байт | SQLite peak projected, МиБ |
|---|---:|---:|---:|---:|---:|---:|
"""
for host,value in projection["hosts"].items():
    for graph in value["graphs"]:
        f=graph["modes"]["full"];p=graph["modes"]["projected"]
        text+=f'| {host} | {graph["files"]} | {mib(f["budget_peak"])} | {mib(p["budget_peak"])} | {f["context"]["max_decoded_capacity_bytes"]} | {p["context"]["max_decoded_capacity_bytes"]} | {mib(p["sqlite"]["before_close"]["peak_bytes"])} |\n'
text+="\n## Парные normal O3 измерения\n\nМедианы 10 fresh consumers, одинаковый 1k store, 8 МиБ record domain, 128 КиБ cache target, одинаковый output protocol. RSS здесь — OS process highwater из существующего observer, а не sampled sum нового Bazel harness; эти столбцы напрямую между отчетами не смешиваются.\n\n| ОС | Full wall, с | Projected wall, с | Full CPU, с | Projected CPU, с | Full RSS, МиБ | Projected RSS, МиБ | Парное full/projected wall |\n|---|---:|---:|---:|---:|---:|---:|---:|\n"
for host,value in projection["hosts"].items():
    f=value["pairs"]["full"];p=value["pairs"]["projected"]
    text+=f'| {host} | {sec(f["process_wall_ns"]["median"])} | {sec(p["process_wall_ns"]["median"])} | {sec(f["os_process_cpu_ns"]["median"])} | {sec(p["os_process_cpu_ns"]["median"])} | {mib(f["os_peak_rss_bytes_at_completion"]["median"])} | {mib(p["os_peak_rss_bytes_at_completion"]["median"])} | {value["paired_wall_full_over_projected"]["median"]:.3f}× |\n'
text+="""
Прогоны дают конечное свидетельство снижения retained context/admission cost и снятия наблюдавшегося 5k admission ceiling. Они не доказывают ускорение произвольного восстановления. При n=10 p95 равен максимуму; диапазоны и все пары доступны в summary/raw JSON. Полный consumer по-прежнему многократно читает записи при маленьком cache target.

## Реализация и границы

Context сохраняет только schema/module/configuration и число source entries. Все пары sources проходят JSON-проверку типа, а полные raw payload/ref bytes проходят проверку целостности до projection: отброшенные поля не обходят authentication. Depset сохраняет порядок и тип Artifact, проверяет ID до выделения String и использует явный геометрический рост Vec. Canonical refs валидируются без построения промежуточного JSON дерева. Один cache использует один вид decoded records.

SQLite наблюдается через memory_used/highwater и db_status cache/schema/statement; значения before_close/after_close сохраняются также на error paths. Common admission между SQLite, Rust, runtime и control-memory пока отсутствует. Производитель, стеки, allocator metadata, Arc/lease bookkeeping, пути, diagnostics и другие потоки остаются за пределами record-домена. M0 и G0–G6 не закрыты. Mac/ARM отложены.

Компиляторный профиль сохранен: O3/fat LTO/одна codegen unit/native CPU/panic abort, оптимизированный C. Это тот же профиль, что у сравнения с Bazel. Полные исходные снимки и SHA позволяют отделить diagnostic allocator от normal executable.

## Материалы

- [Протокол](PROTOCOL.md), [closure и обоснование модели](CLOSURE.md), [replay](REPLAY.md), [аудит](verify.py), [summary](results/summary.json).
- [Windows study](results/windows-study-v1/study.json), [WSL study](results/wsl-study-v1/study.json), [Windows пары](results/windows-pairs-v1/benchmark.json), [WSL пары](results/wsl-pairs-v1/benchmark.json).
- [Сравнение с Bazel](../bazel-comparison/REPORT.md), [предыдущие allocator результаты](../allocations/REPORT.md), [журнал](../activity/actions.jsonl), [RFC](../../docs/architecture/RFC-001.md).
"""
text+="\n## Восстановление журнала\n\nУ Windows probe correctness wrapper отсутствовала внешняя запись завершения. Его stdout содержит итоговый pass 70 групп; все вложенные command receipts, summary, бинарник и source snapshots прошли независимый аудит. Живого harness-процесса нет. В журнал добавлена отдельная retrospective `command_reconciled` с SHA доказательств и неизвестным outer exit code; исходные строки не изменены, успешный exit code не выдуман. Это пробел внешнего журнала, а не новый измеренный результат. Ошибки подготовки и исправления audit-скриптов также сохранены в журнале.\n"
save(HERE/"REPORT.md",text)
print(json.dumps({"status":"reports_generated","paths":[str(HERE/"REPORT.md"),str(BAZEL/"REPORT.md")]}))
