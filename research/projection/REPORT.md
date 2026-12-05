# Проекция записей, типизированные depset и наблюдение SQLite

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
| windows | 1000 | 5.65 | 0.67 | 131440 | 288 | 1.24 |
| windows | 5000 | 28.15 | 3.28 | 803504 | 288 | 5.69 |
| windows | 10000 | 56.29 | 6.43 | 1606720 | 288 | 9.82 |
| wsl | 1000 | 5.65 | 0.67 | 131440 | 288 | 1.23 |
| wsl | 5000 | 28.15 | 3.28 | 803504 | 288 | 5.74 |
| wsl | 10000 | 56.29 | 6.43 | 1606720 | 288 | 9.82 |

## Парные normal O3 измерения

Медианы 10 fresh consumers, одинаковый 1k store, 8 МиБ record domain, 128 КиБ cache target, одинаковый output protocol. RSS здесь — OS process highwater из существующего observer, а не sampled sum нового Bazel harness; эти столбцы напрямую между отчетами не смешиваются.

| ОС | Full wall, с | Projected wall, с | Full CPU, с | Projected CPU, с | Full RSS, МиБ | Projected RSS, МиБ | Парное full/projected wall |
|---|---:|---:|---:|---:|---:|---:|---:|
| windows | 2.034 | 2.055 | 0.898 | 0.898 | 7.85 | 7.86 | 0.989× |
| wsl | 2.245 | 2.243 | 0.246 | 0.244 | 7.50 | 7.50 | 1.001× |

Прогоны дают конечное свидетельство снижения retained context/admission cost и снятия наблюдавшегося 5k admission ceiling. Они не доказывают ускорение произвольного восстановления. При n=10 p95 равен максимуму; диапазоны и все пары доступны в summary/raw JSON. Полный consumer по-прежнему многократно читает записи при маленьком cache target.

## Реализация и границы

Context сохраняет только schema/module/configuration и число source entries. Все пары sources проходят JSON-проверку типа, а полные raw payload/ref bytes проходят проверку целостности до projection: отброшенные поля не обходят authentication. Depset сохраняет порядок и тип Artifact, проверяет ID до выделения String и использует явный геометрический рост Vec. Canonical refs валидируются без построения промежуточного JSON дерева. Один cache использует один вид decoded records.

SQLite наблюдается через memory_used/highwater и db_status cache/schema/statement; значения before_close/after_close сохраняются также на error paths. Common admission между SQLite, Rust, runtime и control-memory пока отсутствует. Производитель, стеки, allocator metadata, Arc/lease bookkeeping, пути, diagnostics и другие потоки остаются за пределами record-домена. M0 и G0–G6 не закрыты. Mac/ARM отложены.

Компиляторный профиль сохранен: O3/fat LTO/одна codegen unit/native CPU/panic abort, оптимизированный C. Это тот же профиль, что у сравнения с Bazel. Полные исходные снимки и SHA позволяют отделить diagnostic allocator от normal executable.

## Материалы

- [Протокол](PROTOCOL.md), [closure и обоснование модели](CLOSURE.md), [replay](REPLAY.md), [аудит](verify.py), [summary](results/summary.json).
- [Windows study](results/windows-study-v1/study.json), [WSL study](results/wsl-study-v1/study.json), [Windows пары](results/windows-pairs-v1/benchmark.json), [WSL пары](results/wsl-pairs-v1/benchmark.json).
- [Сравнение с Bazel](../bazel-comparison/REPORT.md), [предыдущие allocator результаты](../allocations/REPORT.md), [журнал](../activity/actions.jsonl), [RFC](../../docs/architecture/RFC-001.md).

## Восстановление журнала

У Windows probe correctness wrapper отсутствовала внешняя запись завершения. Его stdout содержит итоговый pass 70 групп; все вложенные command receipts, summary, бинарник и source snapshots прошли независимый аудит. Живого harness-процесса нет. В журнал добавлена отдельная retrospective `command_reconciled` с SHA доказательств и неизвестным outer exit code; исходные строки не изменены, успешный exit code не выдуман. Это пробел внешнего журнала, а не новый измеренный результат. Ошибки подготовки и исправления audit-скриптов также сохранены в журнале.
