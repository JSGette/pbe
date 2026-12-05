"""Generate bounded-scope report from independently audited campaign receipts."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def write(path,text):path.write_text(text,encoding='utf-8',newline='\n')
def main():
    audit=json.loads((HERE/'results/summary.json').read_text());assert audit['status']=='pass'
    timings={r['campaign'].split('-')[0]:r['timing'] for r in audit['campaigns'] if r['timing']}
    table=[]
    for host,label in [('windows','Windows / NTFS'),('wsl','WSL2 / ext4')]:
        t=timings[host];cells=[f"{1000*t[k]['median']:.3f} ({1000*t[k]['min']:.3f}–{1000*t[k]['max']:.3f})" for k in ('cold','warm','edit')];table.append('| '+label+' | '+' | '.join(cells)+' |')
    nodes=sum(r['verified_nodes'] for r in audit['campaigns']);actions=sum(r['spawned_actions'] for r in audit['campaigns']);checks=audit['audit_checks']
    write(HERE/'REPORT.md',f'''# Исполняемый DAG: CAS, локальный AC и восстановление

5 декабря 2026. Ветка `poc/m0-benchmarks-20261205`, RFC v0.14.

Реализован и проверен конечный координатор исполняемых задач. Артефакты сразу
публикуются в CAS, локальный AC включен по умолчанию, успешный запрос возвращает
digest-ссылки. `output base`, `bazel-out`/`bazel-bin` и автоматического дерева
результатов у нового прототипа нет. Исходники и точные байты инструмента также
запечатываются в CAS: повторный запуск проходит после удаления исходных путей из
доступного workspace. Это экспериментальный custom action protocol, а не
поддержка произвольных правил Bazel или завершенный M0.

## Что проверено

На каждой платформе: 3 unit-теста координатора и 3 инструмента; 39 актуальных
сценариев, включая 7 некорректных запросов, 5 повреждений/потерь CAS/AC/плана,
ошибку инструмента, повтор после ошибки, timeout и 5 принудительных завершений
координатора. Отдельно реальный Bazel 9.3.3 выполняет тот же инструмент через
`ctx.actions.run`: совпали байты пяти результатов branched/diamond DAG на каждом
хосте. Независимый Python oracle проверяет все завершенные узлы, включая внутренние.

В окончательную сводку входят 78 сценариев корректности, 30 измеряемых запросов,
10 parent-kill случаев, 4 наблюдения живых дочерних процессов (2 в обычной версии
и 2 после публикации CAS в probe); harness не убивает эти дочерние процессы.
Число проверок аудита — {checks}, проверенных результатов узлов — {nodes},
зафиксированных запусков действий — {actions}. Дополнительные Windows check-v1/v2
и WSL check-v1 сохранены как предварительные, в эти итоги не включены.
Два запуска Bazel не считаются замерами производительности.

Проверены изменения источника (4 из 5 действий), окружения (2 из 5), байтов
инструмента (5 из 5); перенос неизменного инструмента дает 0 запусков. Два
идентичных действия объединяются в одно исполнение; недостижимый узел не
исполняется. Теплый AC переживает закрытие процесса, в том числе при стандартной
локации CAS. Проверяются SHA-256 объектов, сохраненные определения AC и digest
плана. В поврежденных случаях запрос завершается ошибкой до dispatch; это не
автоматическое восстановление cache miss.

## Транзакционная граница

Инструмент читает исходники и зависимости прямо из CAS и запускается из CAS.
Выходные 65 байт записываются во временный файл внутри CAS, fsync, затем atomic
create-if-absent hard link публикует объект. Координатор сначала дожидается
завершения процесса, проверяет объект, затем одной SQLite WAL/FULL транзакцией
фиксирует AC и завершение попытки. AC key включает протокол, digest инструмента,
упорядоченные входы с нормализованными именами и явное окружение. Имя узла не
влияет на ключ. Такая нормализация допустима для данного инструмента; общие
компиляторы требуют своего точного контракта путей, argv, платформы и окружения.

До запуска пишется `running`; при новом поколении незавершенные попытки становятся
`abandoned`. В crash-after-running, after-output и before-commit повторяются все
5 задач. After-output останавливается в живом инструменте после записи CAS,
before-commit — в координаторе после wait и проверки: это разные границы.
После commit повторяются 4, один результат читается из AC. Уже
опубликованный объект без AC не считается завершенной задачей. Повторное
исполнение допустимо; exactly-once внешних эффектов не обещается. Существующие
generation leases, Windows Job Object и Linux PDEATHSIG защищают доверенные
прямые дочерние процессы. Probe и normal бинарники разделены.

## Производительность

Пять последовательных cold/warm/edit циклов на платформу, 64 конечных действия,
jobs=2. Сначала Windows, затем WSL; сборки и проверки не совмещаются с замерами.
Cold/edit включают ingestion плана, исходников и инструмента; warm получает
sealed context. Измеряется монотонное время запуска нового процесса до его
завершения через блокирующий wait, без polling CPU/RSS. Проверка файлов и SQL
снимки выполняются после измеряемого интервала. Cold — пустой логический CAS/AC,
но файловый кэш ОС не сбрасывается. Здесь нет daemon/no-op режима.

| Среда | Cold, мс: медиана (min–max) | Warm, мс | Edit, мс |
|---|---:|---:|---:|
{chr(10).join(table)}

В каждом цикле cold запускает 64 действия, warm — 0; edit пересчитывает 20
узлов, чьи байты меняются по независимому oracle. Каждый успешный запрос возвращает
0 материализованных выходных байт. У warm совпадают набор, размер и mtime всех
объектов CAS до/после; дерево экспортов не создается. SQLite и generation metadata
при этом записываются: «нет записи артефактов» не означает «нет дискового I/O».

Это демонстрация стоимости данного конечного DAG с маленькими выходами, не
оценка ускорения реального проекта и не изолированное измерение выигрыша от
отказа от output tree. Нет парного варианта той же реализации с материализацией.
Новые CPU/RSS или сравнение скорости с Bazel здесь не заявляются. Предыдущее
[сравнение времени и памяти с Bazel](../bazel-comparison/REPORT.md) относится к
историческому filegroup/export сценарию; его цифры нельзя переносить на этот DAG.

## Уточнение концепции source tree

Рабочая директория — источник ingestion. Целевой build context ссылается на
неизменяемый Merkle root дерева в CAS; directory entries несут имя, тип, digest
и семантически значимые атрибуты. Файловый API для `load`, `glob`, чтения и
отсутствующих путей должен обращаться к этому снимку. Инкрементальная загрузка
из workspace обязана обнаруживать изменения, а не доверять одному watcher.
CAS/AC и активные snapshot/result leases участвуют в общей политике GC.

В этом прототипе есть плоская sealed карта известных исходников, но нет directory
Merkle nodes, виртуальной файловой системы, отрицательных наблюдений, динамических
чтений, symlink/регистр/Unicode/executable-bit контракта или согласованного снимка
одновременно изменяемого workspace. Изначальная загрузка фиксирует прочитанные
байты; point-in-time snapshot не обещается. Эти задачи остаются открытыми.

## Ограничения и сохраненные неудачи

- Manifest <=1MiB, 1..256 узлов, jobs=1..8, доверенный детерминированный leaf;
  нет произвольных subprocess trees, sandbox, REAPI и общих compiler actions.
- Теплый запрос обходит конечный DAG, читает/хэширует входы и проверяет AC/CAS.
  Это не нормативный exact-root lookup без обхода зависимостей из RFC §2.3.
- Память manifest/control/SQLite/action runtime пока не объединена с предыдущим
  hard ByteBudget. Ни RSS cap, ни whole-engine memory bound не доказаны.
- CAS/AC всегда включены; `--cas` меняет локацию, default PoC — `.pbe-cas` в cwd.
  GC, его настраиваемые параметры, eviction/repair и автоматический miss при
  неполной closure не реализованы. Metadata/logs остаются в CAS/control.
- Power-loss durability, shared storage нескольких координаторов, remote execution,
  общий phase-free scheduler, Mac/ARM и M0/G0–G6 остаются открытыми.
- Windows build-v1 не собрался: rusqlite не принимает u64 как SQL integer.
  Добавлено проверяемое преобразование в i64; ошибка и исходный snapshot сохранены.
  Предварительно найденная самоссылка последнего узла perf fixture исправлена
  до первого запуска. Windows build-v3 и WSL build-v2 прошли без ослабления O3.

Rust 1.94.0, opt-level=3, fat LTO, codegen-units=1, native CPU, panic=abort.
Native C: MSVC /O2 /Ob3 /arch:AVX2 либо GCC -O3 -march=native -mtune=native.
`fast-math`/небезопасная смена семантики не применяются. Linux работает в WSL2
на ext4; Windows — NTFS, одна физическая машина. Это не сравнение независимых
машин или нативной Linux/Windows производительности между собой.

## Материалы

[Протокол и поправка владельца](PROTOCOL.md), [аудит](results/summary.json),
[границы владения](CLOSURE.md), [воспроизведение](REPLAY.md),
[исходники координатора](../native/src/actions.rs), [Bazel rule](action_fixture.bzl),
[Windows correctness](results/windows-check-v3/campaign.json),
[WSL correctness](results/wsl-check-v2/campaign.json),
[Windows timings](results/windows-benchmark-v1/campaign.json),
[WSL timings](results/wsl-benchmark-v1/campaign.json),
[журнал всех действий](../activity/actions.jsonl),
[общий отчет предыдущих этапов](../REPORT.md).
''')
    write(HERE/'CLOSURE.md','''# Ownership and closure: finite CAS-native actions

| Domain | Owner/lifetime | Qualification |
|---|---|---|
| Sealed plan/source/tool blobs | CAS plus SQLite plan entry | Byte integrity; original paths absent on resume; no directory snapshot semantics |
| Output artifact | CAS object published directly by leaf | fsync file, atomic link; no output tree; no host-power-loss proof |
| Local AC | SQLite WAL/FULL transaction | Semantic definition/hash + output digest; committed only after wait/verification |
| Attempts | One coordinator, generation fence | Running before spawn, abandoned on restart, complete with AC transaction |
| Child lifetime | Existing OS containment + shared generation lease | Trusted direct leaves only; parent kill independently observed |
| Ready DAG | Finite in-memory plan | <=256 nodes; not disk-primary general scheduler; no total memory qualification |
| CAS retention | Retained for campaign | Automatic GC, root leases for tree/object eviction and AC repair remain open |
| Source filesystem API | Planned CAS Merkle snapshot | Not implemented: glob/load/negative lookup, mutable-workspace coherence |

Incomplete/corrupt CAS/AC fails closed. Success never silently refers to a missing
object. Future GC-aware miss/recompute must retain the original sealed context,
not reread a mutated workspace. Historical filegroup export paths are experiment
fixtures, not the current product storage architecture.
''')
    write(HERE/'REPLAY.md','''# Reproduce CAS-native executable action evidence

Run from the repository root with Python 3.11 + psutil and the pinned Rust/C
toolchains. Use a fresh output and scratch path for every invocation; existing
receipts are immutable. Wrap each command in `research/harness/run_logged.py`.

```text
python research/actions/prepare.py --output research/actions/results/HOST-build-NEW --bin-dir OWNED/BIN-NEW
python research/actions/run.py --build research/actions/results/HOST-build-NEW/build.json --output research/actions/results/HOST-check-NEW --work OWNED/CHECK-NEW --bazel BAZEL_9_3_3 --mode check
python research/actions/run.py --build research/actions/results/HOST-build-NEW/build.json --output research/actions/results/HOST-benchmark-NEW --work OWNED/BENCH-NEW --bazel BAZEL_9_3_3 --mode benchmark
python research/actions/verify.py --campaign research/actions/results/HOST-check-NEW --campaign research/actions/results/HOST-benchmark-NEW --output research/actions/results/audit-NEW.json
```

Windows needs its MSVC environment. WSL uses Ubuntu ext4 under
`/var/tmp/pbe-m0-20261205`, its own Rust/Cargo/venv paths, and Linux Bazel.
`build.json` pins exact compiler output, flags, source snapshots and normal/probe
binary hashes. The campaign independently snapshots harness/rule sources.
The audit can run offline on committed receipts; each campaign contains raw
stdout/stderr, SQLite row snapshots, output bytes/hashes and process identities.
No imported binary is committed; rebuilding need not reproduce its hash across
different toolchains/paths/hosts. Run host timing campaigns serially after checks;
do not overlap them with builds, audits or other benchmark processes.

Direct CLI: `pbe-actions --cas CAS --plan PLAN --workspace WORKSPACE --tool TOOL`;
resume: `pbe-actions --cas CAS --context CONTEXT`. Omitting `--cas` uses `.pbe-cas`.
Both forms always enable local AC. There is deliberately no `--out` coordinator
option. The companion tool's `--out` form exists only for the actual Bazel oracle;
native execution exclusively uses `--cas-root`. Returned roots are CAS digests.

The fixtures are synthetic and owned. Parent-kill and corruption tests intentionally
destroy only their private processes/data. Normal final publication is performed
by `publish.py`; commit/push/API receipts live outside Git to avoid self-hash loops.
''')
if __name__=='__main__':main()
