"""Render the audit report only from complete diagnostic/supplemental receipts."""
import json
from pathlib import Path
import statistics
import re

ROOT=Path(__file__).resolve().parents[2]
R=ROOT/"research/results"
s=json.loads((R/"summary.json").read_text(encoding="utf-8"))
w=s["hosts"]["windows"];l=s["hosts"]["wsl"]
extra={h:json.loads((R/(h+"-supplement.json")).read_text(encoding="utf-8")) for h in ("windows","wsl")}
env={h:json.loads((R/(h+"-environment.json")).read_text(encoding="utf-8")) for h in ("windows","wsl")}
deps=json.loads((R/"dependency-ledger.json").read_text(encoding="utf-8"))

def med(host,path):
    obj=host
    for k in path.split("."):obj=obj[k]
    return obj["median"]

def ms(host,path):return f'{med(host,path):.3f}'
def case(host,n):
    return json.loads((ROOT/host["cases"][f"P{n:02}"]["file"]).read_text(encoding="utf-8"))["data"]

metric_rows=[]
for title,path,unit in [
    ("Точный поиск, 100k зависимостей + 100k посторонних","exact_100k.lookup_ms","мс"),
    ("Открытие БД для того же поиска","exact_100k.open_ms","мс"),
    ("Точный поиск, 1M + 1M после индексов","exact_1m.lookup_ms","мс"),
    ("Открытие БД 1M + 1M","exact_1m.open_ms","мс"),
    ("SQLite: случайные чтения 10k записей","storage.sqlite.reads_per_s","операций/с"),
    ("RocksDB: те же чтения","storage.rocks.reads_per_s","операций/с"),
    ("SQLite: синхронные коммиты по 100 записей","storage.sqlite.sync_batches_per_s","коммитов/с"),
    ("RocksDB: те же коммиты","storage.rocks.sync_batches_per_s","коммитов/с"),
    ("Фазовый барьер, 0,1 с + subprocess 0,1 с","phase_timing.barrier_ms","мс"),
    ("Перекрытие той же работы","phase_timing.overlap_ms","мс"),
    ("Снижение wall time в синтетической паре","phase_timing.paired_wall_reduction_pct","%"),
    ("Rust packed codec: кодирование + декодирование 10k","codec.packed_ms","мс"),
    ("Rust serde_json: кодирование + декодирование 10k","codec.json_ms","мс"),
    ("Ручной OTLP subset: 1k сообщений","wire.hand_ms","мс"),
    ("Generated protobuf: 1k сообщений","wire.generated_ms","мс")]:
    metric_rows.append(f"| {title} | {ms(w,path)} | {ms(l,path)} | {unit} |")

descriptions=[
("P00","Таймеры, typed OTLP и локальный журнал","Реальные protobuf-сообщения; 1k/100k; 5×100 мс калибровки","Нативная стоимость SDK, 10M событий, process-tree CPU и бюджеты не доказаны"),
("P01","Персистентное каноническое дерево","1k/10k ключей, 100 снимков; медиана чтений на edit 11,5→12,5","10M/1k снимков и VFS не проверены; dict-контроль не имеет равной долговечности"),
("P02","Приватные представления и пути","Копии изолированы; traversal отклонен; capabilities ОС записаны","Нет race-safe handle API, reparse/ABA/watch overflow; строгий режим не поддержан"),
("P03","SQLite против RocksDB","Оба реальных движка; WAL включен, FULL/sync; одинаковые ключи/данные/батчи","Разные полные memory budgets; нет packs, 100M, full-disk/power-loss паритета. Оставить SQLite reference"),
("P04","Exact hit и root lease","Fresh process, SQL authorizer, IO traps; 100k и 1M; revoke/corrupt/GC","Порог задержки не квалифицирован; 100M посторонних и восстановление orphan lease отсутствуют"),
("P05","Дисковое состояние и byte budget","Цепочка 100k без рекурсии, 10k fan-in/waiters, вложенные leases","Модель, не полный typed evaluator; 1M waiters, fairness и общий лимит 512MiB не доказаны"),
("P06","Повторное использование по наблюдениям","10k последовательных правок и отдельно 10k независимых 10-edit schedules","Модель selector/absence/glob/env; capture Starlark и producer+4/+10 на настоящих правилах отсутствуют"),
("P07","Запуск до конца discovery","Реальный subprocess проходит причинный latch; барьерный контроль не проходит","Discovery синтетическое; это не сравнение PBE с Bazel/Skymeld и не полный 1-секундный gate"),
("P08","Общий producer и отмена","64 подписчика → 1 процесс; отмена инициатора; разные env; last cancel cleanup","Нет Job Objects/process groups для потомков и двустороннего REAPI"),
("P09","Starlark и поля providers","Реальные starlark-rust и Bazel: общий corpus, lambda, 2 отрицательных случая","Модель projection отдельно; нет full API, frozen providers/depsets/runfiles/aliases/closures"),
("P10","Телеметрия и обязательный журнал","Реальный SDK: HTTP503→200, одинаковый retry payload; 1000 required facts при sampling off","Нет BEP bridge, 100M flood, 16MiB общего бюджета, partial-success/429 и профилирования"),
("P11","Настоящая семья правил","Неизмененный native.filegroup в Bazel, cquery closure, повтор после edit","Только oracle baseline. PBE не исполняет эти правила; Go/Datadog/cohort еще не проверены"),
("P12","Композиция","2 immutable views, edit isolation, переоткрытие соединения, lease+GC+fact","Модель, не native engine; 10 views, fresh-process late-consumption и полный chaos отсутствуют"),
("P13","Компактное состояние runtime","Нативный Rust: 100k contiguous против boxed, 5 циклов","Только размещение/аллокации; нет matched tuned Tokio/std scheduler. Собственный runtime отложить"),
("P14","Компактный codec","Нативный Rust, 10k записей, 20k malformed/truncated buffers","Разные decoded representations; нет whole-engine win, Miri/sanitizers/SIMD/allocator matrix. Кандидат, не promotion"),
("P15","Узкий wire encoder","1000 сообщений декодированы официальным protobuf; unknown field и 4 malformed","Ручной Python encoder медленнее; сохранить generated protobuf и готовый transport; BEP/REAPI отсутствуют"),
("P16","Append catalog","100 публикаций; torn manifest и поврежденный payload отклоняются","Нет восстановления предыдущего root, SQL-транзакций, operational state и concurrent GC; custom store отложить")]
table=[]
for name,title,observed,decision in descriptions:
    wp=w["cases"][name]["file"].removeprefix("research/");lp=l["cases"][name]["file"].removeprefix("research/")
    table.append(f"| {name} {title} | [Windows]({wp}) / [WSL]({lp}) — diagnostic pass | {observed} | {decision} |")

stress=[
("S01","Sparse inventory 100M","100k/1M unrelated exact fixture; 100M не выполнен"),
("S02","Deep 1M","1M store dependency chain/leased GC выполнены; evaluator только100k"),
("S03","Wide fan-in/out 1M","10k fan-in; 1M и fan-out не выполнены"),
("S04","Diamond 1M","Не выполнен"),
("S05","Overlay 1M/10M, 100/1k snapshots","1k/10k ключей и100 снимков; полная шкала не выполнена"),
("S06","10k selector edits","10k edits +100k проверок в10k независимых schedules модели; native capture не выполнен"),
("S07","FS policy/races/watch overflow","Статические paths/copies/capabilities; races/overflow не выполнены"),
("S08","64-view cohorts","64 подписчика одного subprocess; native graph/REAPI cohort не выполнен"),
("S09","100k early actions","Один child + latch +5 timing pairs;100k не выполнен"),
("S10","Store 100M/quota/full-disk","10k comparative writes;2M store records supplemental;full-disk не выполнен"),
("S11","Crash/recovery","4 real process-kill publication points;power-loss/orphan-owner recovery не выполнены"),
("S12","Remote chaos","Не выполнен"),
("S13","100M telemetry flood","100k local facts,1000 required events,503 retry;100M/16MiB не выполнены"),
("S14","24h soak","Не выполнен"),
("S15","Unsupported semantics","2 native language errors,4 model provider rejections; полный inventory не выполнен"),
("S16","Real Datadog/Go bundle","Bazel filegroup baseline;полная PBE semantic closure не выполнена"),
("S17","1M parked continuations","10k disk wait rows;full runtime1M не выполнен"),
("S18","10M compact records","10k codec/100k layout;10M/miri/sanitizers не выполнены"),
("S19","Wire flood/parity","1000 узких OTLP сообщений;BEP/REAPI/flood не выполнены"),
("S20","Custom DB transaction/fault parity","Torn/corrupt rejection;durability/transactions/GC parity не выполнены")]

clock=env["windows"].get("wsl_clock_observation",{})
report=f'''# PBE: отчет о M0-диагностике и проверке идей P00–P16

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

Исторические 15 604 actions, отдельные23/23 runfiles, старые suite totals и
Datadog timings не засчитывались как новые результаты PBE. Пейджинг
configured-target result не доказывает восстановление всей semantic closure.
Provider definitions, runfiles/depsets, configurations, actions и late consumers
должны проверяться отдельно; в текущей реализации эта граница остается открытой.

## Стенд и измерения

Windows: `{env['windows']['platform']}`, Python {env['windows']['python'].split()[0]},
{env['windows']['logical_cpus']} logical CPU, память {env['windows']['memory']['total']/2**30:.1f} GiB.
WSL: `{env['wsl']['platform']}`, Python {env['wsl']['python'].split()[0]},
память гостя {env['wsl']['memory']['total']/2**30:.1f} GiB. Это один физический
компьютер, а не независимые машины. Windows scratch — NTFS, Linux scratch — ext4
`/var/tmp`. VM/антивирус/power policy/фоновые пользовательские процессы не
контролировались. Файлы исходников WSL находятся на `/mnt/c`.

Использованы официальные проверенные по SHA-256 Bazel9.3.3, source commit
`b592da4fc035ac04d163aa8700b594793edadba5`, Rust1.94.0, starlark0.14.3,
RocksDict0.3.29, protobuf7.36.2, OTel SDK1.46.1. SQLite версии:
Windows {env['windows']['sqlite']}, WSL {env['wsl']['sqlite']}.
[Dependency ledger](results/dependency-ledger.json) содержит {len(deps['rust'])}
Cargo packages, включая сам probe и target-specific closure, и {len(deps['python'])}
Python distributions, включая инструменты окружения. Features/licenses записаны;
это не измерение linked-size и не закрытый production dependency budget. `sha2`
объявлен прямой Rust-зависимостью, но в этих probes не используется.

Базовые пары чередуют порядок AB/BA; n=5. Приведены только описательные медианы;
min/max и все наблюдения сохранены. RFC требует >=10 пар и больше выборок для
p95: эти требования **не выполнены**, поэтому статистической qualification нет.
Для коротких операций шум/аллокации/разные представления особенно существенны.
Fresh process означает холодный процесс, а не сброшенный OS page cache.
CPU worker не включает все процессы на Windows; sampled RSS с шагом10мс — нижняя
оценка, и его нельзя выдавать за общий предел памяти. OS high-water mark worker
записан отдельно; descendants и collector требуют дальнейшего полного учета.

UTC Windows и WSL не синхронизирован для исследований. Измеренное смещение WSL
от midpoint Windows: {clock.get('midpoint_skew_seconds',float('nan')):.3f} с
при неопределенности ±{clock.get('uncertainty_seconds',float('nan')):.3f} с.
Используются monotonic durations и порядок добавления записей, а не разности
межсистемных UTC timestamps.

## Численные результаты

| Наблюдение | Windows | WSL | Единица |
|---|---:|---:|---|
{chr(10).join(metric_rows)}

Packed codec занимает {w['codec']['packed_bytes']:,} байт против
{w['codec']['json_bytes']:,} JSON, но он возвращает tuples/strings, а JSON —
динамические Value/maps. Это полезный локальный сигнал, не доказанный выигрыш
движка. Layout probe также сравнивает размещение и аллокации, а не scheduler.
У SQLite и RocksDB одинаковые данные, WAL и синхронные commit boundaries, но
разные полные memory budgets и внутренние операции; замена store не одобрена.
Commit/s в таблице — батчи по100, их нельзя подписывать records/s.

На 100k графе Windows exact lookup имеет наблюдения выше5мс; лимит RFC не доказан.
В дополнительном 1M-прогоне медиана WSL составляет {ms(l,'exact_1m.lookup_ms')} мс,
тоже выше5мс: нулевой обход графа сам по себе не закрывает latency gate.
Отдельный лимит warm≤1мс также не доказан. Supplement1M использует исправленную
схему с индексами, поэтому его нельзя выдавать за чистый slope-тест относительно
старой100k схемы. SQL authorizer запрещает чтение edges и изменение любых таблиц,
кроме pins, во время lookup; IO traps ловят Python source access, не все native
syscalls. Сам Store — Python/SQLite reference, не native PBE engine.

## Результаты всех идей и решения

`diagnostic pass` означает только успешность объявленного малого эксперимента.

| Идея | Evidence | Что проверено | Решение / незакрытая граница |
|---|---|---|---|
{chr(10).join(table)}

## Большой граф, crash и независимые seeds

На каждой ОС отдельный дополнительный прогон построил1M dependency records и1M
посторонних records. Пять новых процессов читали root при запрещенном обходе
ребер и Python source IO. GC при живом root lease удалил ровно1M посторонних
records, сохранив цепочку. Время GC: Windows
{extra['windows']['exact_scale']['data']['gc_with_lease_ns']/1e9:.3f} с, WSL
{extra['wsl']['exact_scale']['data']['gc_with_lease_ns']/1e9:.3f} с. Полный wall
дополнения: Windows {extra['windows']['wall_ns']/1e9:.3f} с, WSL
{extra['wsl']['wall_ns']/1e9:.3f} с, включая создание данных.

Каждая среда прошла10000 независимых mutation schedules ×10 edits и10000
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
   остановлен на217,153с total wall; его результат не засчитан. Добавлены индексы
   edges.child/bindings.value/pins.value. Повторный1M GC завершился; старые query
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
{chr(10).join('| '+a+' | '+b+' | '+c+' |' for a,b,c in stress)}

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
'''
report=re.sub(r'([А-Яа-яёЁ])(\d)',r'\1 \2',report)
report=re.sub(r'(\d)([А-Яа-яёЁ])',r'\1 \2',report)
(ROOT/"research/REPORT.md").write_text(report,encoding="utf-8")
gates={name:{"correctness":{"declared_diagnostic":"pass_on_windows_and_wsl","full_required_contract":"incomplete"},
    "measurement_validity":"descriptive_only_not_RFC_qualification",
    "performance":"not_promoted","scale":"partial_see_stress_ledger",
    "platforms":{"windows_x86_64":"diagnostic_pass","wsl2_linux_x86_64":"diagnostic_pass","macos_arm64":"deferred_by_user","linux_arm64":"deferred_unavailable"},
    "integration":"no_full_native_engine","decision":decision,"evidence":observed}
    for name,title,observed,decision in descriptions}
(R/"gate-ledger.json").write_text(json.dumps({"G0":"NO_GO_M0_INCOMPLETE","ideas":gates,
    "stress":[{"id":a,"requirement":b,"coverage":c} for a,b,c in stress]},ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({"report":"research/REPORT.md","characters":len(report),"authoritative_cases":34,"m0":"incomplete"}))
