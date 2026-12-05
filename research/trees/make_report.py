"""Render source-tree findings from the final independently replayed audit."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
def write(name,text):(HERE/name).write_text(text,encoding='utf-8',newline='\n')
def main():
    audit=json.loads((HERE/'results/summary.json').read_text());assert audit['status']=='pass'
    table=[]
    for campaign in audit['campaigns']:
        if not campaign['timing']:continue
        t=campaign['timing'];label='Windows / NTFS' if campaign['campaign'].startswith('windows') else 'WSL2 / ext4'
        table.append('| '+label+' | '+' | '.join(f"{1000*t[k]['median']:.3f} ({1000*t[k]['min']:.3f}–{1000*t[k]['max']:.3f})" for k in ('cold','unchanged','edit','query'))+' |')
    write('REPORT.md',f'''# Дерево исходников в CAS: Merkle-снимки и исполнение без workspace

5 декабря 2026. RFC v0.15; ветка `poc/m0-benchmarks-20261205`.

Реализован следующий слой концепции: файлы, каталоги и descriptor снимка хранятся
в едином CAS. Снимок имеет неизменяемый корневой digest. `pbe-tree` читает файлы,
перечисляет каталоги, выполняет ограниченный glob и возвращает доказательства
отсутствия путей относительно этого корня. Контекст действия v2 читает из снимка
также план и исполняемый инструмент. После переноса workspace в карантин сборка
успешно выполняется, затем повторяется из локального AC с нулем запусков задач.
Выходного дерева по-прежнему нет. Это конечный переносимый профиль, а не полная
совместимость файловой системы или Starlark/Bazel VFS.

## Результаты проверок

Актуальные кампании содержат 60 запросов дерева на Windows и 61 в WSL,
10 запросов интеграции с действиями и 78 регрессионных запросов прежнего
координатора: всего 209 запросов корректности. Еще 40 запросов относятся к
производительности. В каждом из трех бинарников выполняются 6 unit-тестов,
всего 18 запусков тестов на хост. Число проверок аудита — {audit['total_checks']} ({audit['tree_checks']} дерево,
{audit['action_checks']} исполнение/AC). Предварительные tree check-v1 сохранены,
но в эти итоги не включены.

Четыре запуска реального Bazel 9.3.3 через `ctx.actions.run` — интеграция и
регрессия на каждом хосте — подтвердили байты пяти результатов diamond DAG.
Это проверки корректности, не сравнение скорости с Bazel. Независимый Python
oracle заново строит directory/descriptor JSON, вычисляет SHA-256 и сравнивает
полную closure с перечитанными объектами CAS. Аудитор повторяет хеширование
сохраненных metadata, проверяет имена, атрибуты, directory witnesses, AC keys,
порядок событий и транзакционные границы. Исходники и бинарники привязаны к
прошедшим O3-сборкам; ранние неизменяемые снимки сохранены отдельно.

Одинаковые байты/имена/атрибуты дали один корень на обоих хостах:
`7ce8ef4815ee72ed8614bd45072d6014293c1ec77b4ce0dd6c98961dd1988cdd`.
Он не зависит от физического пути и порядка создания файлов. Проверены изменение,
добавление, удаление, переименование файла и появление пустого каталога. Старый
корень продолжает возвращать старые байты. Изменение одного листа в тесте создает
ровно 4 новых объекта: файл, его каталог, корневой каталог и descriptor снимка;
остальные поддеревья сохраняют digest.

Проверены точный регистр lookup, пустые каталоги, `*`/`?`/`**`, отсутствие файла,
некорректные пути и glob, поврежденные/пропавшие объекты и неверная регистрация
корня. Отсутствие определяется сохраненным каталогом и его digest; запрос не
обращается к live workspace. `stat`/glob проверяют traversed directory metadata;
содержимое файла проверяется при read/action admission, а не обязательно при
одном перечислении имен. Read ограничен 1MiB; большие исходники разрешено
запечатать, но этот JSON-интерфейс их целиком не возвращает.

Интеграция проверяет ContextId и AC раздельно: посторонний файл меняет корень и
контекст, но дает 0 запусков действий. Измененный исходник инвалидирует 4 из 5
действий. Копии настоящих CAS/контекстов из v0.14 прочитаны новым координатором
на обоих хостах: v1 сохраняет формат, повтор дает 0 запусков и те же байты.
Оригинальные старые CAS и сырые отчеты не изменялись. Новая регистрационная
таблица добавляется совместимо, без переписывания прежних action records.

## Публикация снимка и сбои

Первый проход читает дерево и помещает кандидатные объекты в CAS. Второй
независимо перечисляет и хэширует workspace. Только совпавшее дерево допускается
к WAL/FULL регистрации root. Проверено изменение между проходами: публикация
отклоняется. Убийство до регистрации оставляет недоступный для запросов кандидат;
после регистрации корень читается новым процессом без workspace. Кандидатные
байты не означают опубликованный снимок. Исходные orphan objects сохранены.

Это обнаружение проверенных изменений, не atomic point-in-time snapshot активно
меняющейся или враждебной файловой системы: ABA/гонки между отдельными чтениями
не исключены. Metadata/mtime не считаются единственным доказательством свежести.
Существующая generation-блокировка сериализует команды одного CAS. Автоматический
GC, concurrent readers/collectors и lease-защита нового дерева еще не квалифицированы;
во время эксперимента все объекты сохраняются.

## Переносимый профиль и ограничения платформ

`portable-ascii-v1` допускает обычные файлы и каталоги с ASCII-именами до 128
байт, точным регистром и упорядоченным перечислением. Отклоняются case-fold
коллизии, Windows-reserved/неоднозначные имена, symlink/reparse entries и special
files. Нет молчаливого Unicode/case преобразования или следования ссылкам.
Глубина ограничена 64, весь проход — 10 000 entries, каталог — 4096 entries,
directory metadata — 1MiB. Снимок явно записывает исключение выбранного CAS
поддерева; workspace внутри самого CAS отклоняется.

Unix execute-bit boolean сохранен: его изменение меняет tree root при неизменных
байтах файла. Windows записывает false, поскольку POSIX-бита там нет. Создать
обычный symlink на Windows не удалось: WinError 1314; его реальный Windows-тест
не объявлен пройденным. Отдельно созданный directory junction успешно отклонен.
В WSL проверено отклонение настоящего symlink. Поддержка Unicode, symlink semantics,
ACL/расширенных атрибутов и общей межплатформенной VFS остается открытой.

## Стоимость

Пять cold/unchanged/edit циклов на каждом хосте: 1000 маленьких файлов в 20
каталогах, плюс пустой каталог. После каждого edit workspace уходит в карантин;
отдельный новый процесс выполняет `glob **/*.txt` по готовому root. Cold имеет
пустой логический CAS. Кэш ОС не сбрасывается; Python oracle читает исходники
перед измерением, поэтому это не disk-cold тест. Время монотонное, от запуска
процесса до blocking wait. Подготовка fixture, oracle и последующий аудит CAS
в измеряемый интервал не входят. Windows измерена перед WSL без параллельных
сборок/проверок/замеров. Диапазон — min–max пяти образцов.

| Среда | Cold, мс | Unchanged, мс | Edit, мс | Готовый root: glob, мс |
|---|---:|---:|---:|---:|
{chr(10).join(table)}

Cold создает 1023 CAS-объекта; unchanged — 0; одно изменение — 4.
Однако повторное создание снимка все еще читает и хэширует весь workspace дважды.
Первый проход пишет временные incoming-файлы даже при уже существующих объектах;
попадание проверяет существующий CAS blob. Поэтому «0 новых объектов» не означает
«0 дисковых записей» или инкрементальную загрузку. Эти цифры измеряют текущий
прямолинейный ingestion, а не будущую watcher/index оптимизацию.

Запрос к готовому root не читает source bytes/workspace: glob обходит directory
metadata. При этом CLI меняет generation/SQLite metadata и печатает 1000 имен.
Это не exact-result lookup без обхода дерева и не обещание zero-I/O/no-op.
Новые CPU/RSS и ускорение относительно Bazel не измерялись. Предыдущее
[сравнение с Bazel](../bazel-comparison/REPORT.md) остается отдельным историческим
filegroup/export сценарием; переносить его результаты на новый source-tree путь нельзя.

## Что осталось

Следующий шаг по производительности — инкрементальный ingestion с проверяемой
свежестью и повторным использованием неизменившихся directory nodes, без ложного
доверия watcher/mtime. Также открыты интеграция snapshot API с Starlark `load`/glob
и графом наблюдений, динамические source reads, общее VFS поведение, согласованный
снимок при редактировании, GC/leases/repair, exact-root fast path, disk-primary
general scheduler и whole-engine ByteBudget. Конечный manifest/metadata/runtime
пока не входят в прежнюю жесткую квоту памяти. M0/G0–G6 не закрыты; Mac/ARM отложены.

Обе первые native сборки прошли с Rust 1.94.0, O3, fat LTO, одним codegen unit,
native CPU и panic=abort; C — MSVC /O2 /Ob3 /arch:AVX2 либо GCC -O3 -march=native
-mtune=native. Warning Python о лишнем escape в glob исправлен без изменения
шаблона; исходный stdout/stderr сохранен. Финальные check-v2 добавляют проверку
junction и настоящего v0.14 контекста; результаты v1 не переписывались.

## Материалы

[Протокол](PROTOCOL.md), [аудит](results/summary.json), [closure](CLOSURE.md),
[replay](REPLAY.md), [native source view](../native/src/source_tree.rs),
[Windows correctness](results/windows-check-v2/campaign.json),
[WSL correctness](results/wsl-check-v2/campaign.json),
[Windows timings](results/windows-benchmark-v1/campaign.json),
[WSL timings](results/wsl-benchmark-v1/campaign.json),
[журнал](../activity/actions.jsonl), [общий отчет](../REPORT.md).
''')
    write('CLOSURE.md','''# Source snapshot closure ledger

| Domain | Representation and ownership | Qualified boundary |
|---|---|---|
| Source file | Immutable CAS byte blob | SHA-256 plus executable boolean in parent entry; no inode/ACL contract |
| Directory | Canonical sorted JSON CAS node | Exact portable names, entry kind/digest/execute bit, empty directories |
| Source snapshot | CAS descriptor + WAL/FULL registered root | Protocol/profile/tree/exclusion closure; candidate alone is not published |
| Read/list/glob/absence | Root-bound view and directory witnesses | No live-workspace fallback; bounded finite API, no Starlark integration |
| Action context v2 | Root plus sealed plan/tool/known source binding | Source-free execution, semantic AC reuse, real Bazel byte oracle |
| Legacy action context v1 | Original encoding unchanged | New coordinator replays copied real v0.14 CAS without execution |
| Ingestion consistency | Two equal complete scans | Detects tested between-pass change; not atomic/hostile workspace snapshot |
| Lifetime | Existing coordinator/generation file locks | One command per CAS, direct action leaves retain prior containment |
| Retention | All experiment objects retained | Automatic tree GC/leases, eviction/repair and host-power loss remain open |
| Memory | Finite metadata/scan caps | No total RSS/hard ByteBudget qualification |

Windows real symlink creation was unavailable (WinError 1314); junction rejection
was exercised. WSL symlink rejection and POSIX execute-bit changes were exercised.
Do not treat platform capability absence as a pass. Output trees remain absent;
source snapshots and generated outputs use the same CAS representation.
''')
    write('REPLAY.md','''# Replay source-tree evidence

Use fresh result/bin/scratch directories. Preserve old runs. Every command should
be wrapped in `research/harness/run_logged.py` with a descriptive action name.

```text
python research/trees/prepare.py --output research/trees/results/HOST-build-NEW --bin-dir OWNED/BIN-NEW
python research/trees/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-check-NEW --work OWNED/CHECK-NEW --bazel BAZEL_9_3_3 --mode check
python research/actions/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-regression-NEW --work OWNED/REGRESSION-NEW --bazel BAZEL_9_3_3 --mode check
python research/trees/run.py --build research/trees/results/HOST-build-NEW/build.json --output research/trees/results/HOST-benchmark-NEW --work OWNED/BENCH-NEW --bazel BAZEL_9_3_3 --mode benchmark
python research/trees/verify.py --campaign research/trees/results/HOST-check-NEW --campaign research/trees/results/HOST-benchmark-NEW --regression research/trees/results/HOST-regression-NEW --output research/trees/results/audit-NEW.json
```

The legacy-v1 integration check copies the closed CAS named by the original
`research/actions/results/windows-check-v3/cases/cold/receipt.json` or
`wsl-check-v2/cases/cold/receipt.json`. A new machine must first reproduce that
v0.14 campaign at its pinned commit and restore the closed CAS at the exact
absolute location recorded by the published receipt. The current fixture selects
that receipt path explicitly; a different machine/layout requires a deliberate
harness path adaptation, never rewriting archived receipts. Raw receipts alone
do not reconstruct an executable CAS. Do not silently skip this prerequisite.
Committed offline evidence can be audited without that state.

Native CLI:

```text
pbe-tree --cas CAS --op snapshot --workspace WORKSPACE
pbe-tree --cas CAS --op read --root ROOT_DIGEST --path src/a.txt
pbe-tree --cas CAS --op glob --root ROOT_DIGEST --path **/*.txt
pbe-actions --cas CAS --source-root ROOT_DIGEST --plan plan.json --tool tool.exe
pbe-actions --cas CAS --context CONTEXT_DIGEST
```

Quote glob arguments in shells that expand them. On Linux the fixture executable
is named `tool`; all plan/tool paths in source-root mode are logical snapshot
paths. Neither query nor action-source-root mode needs a workspace argument.
Windows uses the pinned MSVC environment; WSL uses its own Rust/Cargo/venv paths
and ext4 under `/var/tmp/pbe-m0-20261205`. Run timed hosts serially after checks.

The build pins native source, compiler/flags and binary hashes. Each campaign
pins its harness/oracle and preserves exact stdout/stderr, root rows, CAS object
hashes, metadata bodies and fault markers. Historical action audits now default
to pinned source snapshots; use `--require-current-source` only when intentionally
qualifying a current build. Final Git/push/API receipts live outside the repo.
''')
if __name__=='__main__':main()
