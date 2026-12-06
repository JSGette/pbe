"""Render final report and advance the existing RFC/closure ledger after audit."""
import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];s=json.loads((HERE/'summary.json').read_text());assert s['status']=='pass'
lines=['# Общий бюджет памяти в минимальной CAS/AC/evaluator композиции','',
'Решение: **qualify-b4-finite-composition-admission**. Квалифицирован ограниченный общий путь SQLite CAS + локальный AC + evaluator на Windows/WSL. Полные G2/G0/M0 остаются открытыми.','',
'## Что сделано','',
'Повторно использованы неизменяемая композиция c3, state machines evaluator/worker из v9 и точное чтение pg1. Добавлен общий ledger с атомарным предварительным резервированием и RAII. Новый allocator, runtime или формат CAS не вводились. Артефакты и source/plan/context/target остаются в CAS; local AC включен по умолчанию, output base отсутствует.','',
'RAM-профили: 64/128/256/512 МиБ. Runtime резервирует 4 МиБ, platform overhead — 8 МиБ, SQLite — B/4, Store scratch — 4 МиБ, evaluator — 4 МиБ. Worker резервирует стек, payload и очереди до запуска, освобождает после join и уничтожения каналов. Атомарный буфер отдельно допускается до B/8; удерживающий Arc сохраняет резерв. SQLite получает настоящий native hard-heap limit.','',
'Проверки различают резерв, фактические requested Rust allocations, native SQLite current/high-water и peak RSS. Дисковая квота задается отдельно. Размеры источника, policy, control lines, metadata copies, directory inventory и relocation trace ограничены до пропорционального роста. Relocation возвращает последние 32 снимка и явное число пропущенных.','',
'Полный перечень владельцев, время жизни и ограничения приведены в [OWNERSHIP.md](OWNERSHIP.md); исходные требования — в [PROTOCOL.md](PROTOCOL.md).','',
'## Итоговая квалификация b4','',
'На **каждой ОС**: 10 000 seeded schedules модели ledger (640 000 шагов), 64 раунда настоящей конкуренции 16 потоков; 10 000 интегрированных CAS I/O schedules; 16 проверок worker inputs; четыре RAM-профиля с отказом/повтором в одном процессе; 34 группы прежней composition correctness/recovery/reader/GC. Все 120 сочетаний shape/workers/subscribers/cancel покрыты.','',
'Модель независимо воспроизвела 77 088 допусков и 244 468 отказов. Проверены переполнение счетчика, наблюдающий отрицательный контроль, удержание буфера последним Arc, rollback вложенного допуска. Worker inputs включают валидный 1 МиБ payload, checksum mismatch, short read и missing file.','',
'В каждом RAM-профиле native SQLite allocation failure откатывает транзакцию; исчерпание Store/worker reserve и oversized atomic value дают ResourceExhausted, затем допустимый запрос проходит без перезапуска. Значение ровно B/8 проходит при общем резерве ровно B. SQL native live возвращается к нулю, ledger — к двум базовым leases / 12 МиБ. RSS остается ниже соответствующего профиля.','',
'В stress исходный файл удален до вычисления: workers читают реальные диапазоны CAS-пакета и сверяют SHA256. Проверены независимые I/O и общий producer, 1/4/8/16 workers, 1/2/4/16/64 subscribers, отмена первоначального/всех subscribers, generation fence и отказ поздней completion. Проверка Python независимо восстанавливает IDs, значения и число producer executions.','',
'| Метрика b4 | Windows | WSL |','|---|---:|---:|']
w=s['hosts']['windows'];l=s['hosts']['wsl']
for name,f in [
('Интегрированные schedules',lambda h:str(h['stress']['seeds'])),
('Отмена последнего/всех subscribers',lambda h:str(h['stress']['cancelled_schedules'])),
('p99 cancel + worker join, мс',lambda h:f"{h['stress']['cancel_cleanup_p99_ns']/1e6:.3f}"),
('Максимум cancel + join, мс',lambda h:f"{h['stress']['cancel_cleanup_max_ns']/1e6:.3f}"),
('p99 полного cancel-запроса, мс (верхняя граница)',lambda h:f"{h['cancel_upper_bound']['p99_full_request_ns']/1e6:.3f}"),
('Максимум полного cancel-запроса, мс',lambda h:f"{h['cancel_upper_bound']['max_full_request_ns']/1e6:.3f}"),
('Peak charged в stress, МиБ',lambda h:f"{h['charged_peak_bytes']/(1<<20):.2f}"),
('Peak Rust requested в stress, МиБ',lambda h:f"{h['stress_rust_peak_bytes']/(1<<20):.2f}"),
('Peak SQLite requested в stress, МиБ',lambda h:f"{h['stress_sqlite_peak_bytes']/(1<<20):.2f}"),
('Peak RSS долгоживущего stress-процесса, МиБ',lambda h:f"{h['stress_rss_bytes']/(1<<20):.2f}")]:lines.append(f'| {name} | {f(w)} | {f(l)} |')
lines+=['','Порог отмены p99≤1с сохранен. Qualification запускалась с возможным перекрытием других qualification: это измерения нагруженного локального хоста. Сумма loop+join не включает промежуточную диагностическую обработку. Поэтому отдельно выполнены 1000 all-cancel запросов на ОС (25 повторов × 2 shapes × 4 workers × 5 subscriber counts): **время всего нативного запроса до освобождения ресурсов** также проходит порог. Оно включает даже работу до отмены и дает консервативную верхнюю границу cleanup. Финальная сериализация ответа/observer идут позже. Это не обещание предельной задержки произвольного системного I/O; 10k schedules не являются 24-часовым soak.','',
'## Цена admission: тот же бинарник, serial-host','',
'После обеих квалификаций — O3/fat LTO/native CPU, 5 блоков с чередующимся порядком enforce/observe, 160 измерений + 32 сохраненных warmup на ОС. Observe отключает admission/native heap cap только как диагностический контроль. Точный AC hit и настоящий miss сравниваются при 1k/10k chain; перед miss binding удаляется. Все результаты и IDs совпали.','',
'Время включает parse/open/работу/close/teardown нативной операции; не включает финальную сериализацию ответа и Python observer. Полные process-wall/RSS/raw receipts также сохранены. Данные прогреты подготовкой; это не cold-device тест, не сравнение с Bazel и не утверждение глобального ускорения.','',
'Таблица: медиана времени enforce и медиана пяти **парных** отношений enforce/observe. Отношение >1 означает накладные расходы. Пять повторов не дают основания трактовать небольшие отличия как устойчивый выигрыш.','',
'| RAM, МиБ | Demand | Операция | Windows, мс | W ratio | WSL, мс | L ratio |','|---:|---:|---|---:|---:|---:|---:|']
for a,b in zip(w['performance'],l['performance'],strict=True):lines.append(f"| {a['ram_mib']} | {a['count']} | {a['action']} | {a['enforced_median_ms']:.3f} | {a['paired_ratio_median']:.3f} | {b['enforced_median_ms']:.3f} | {b['paired_ratio_median']:.3f} |")
lines+=['','Все выбросы, min/max парных отношений и peak RSS по каждой точке находятся в [summary.json](summary.json). Порог ускорения не вводился: обязательная цель — корректное ограничение памяти, а измерение показывает его стоимость. Observe не является кандидатом к выбору.','',
'## Ход работы, ошибки и границы','',
'b1 собрался и прошел Windows composition; b2 добавил streamed stress; b3 прошел оба host proof и composition. При чтении исходников найдены накопление relocation snapshots и копирование metadata до проверки размера. Их устранение в b4 потребовало повторить квалификацию до performance. Сохранены предварительные источники и результаты; они не подменяют финальные b4.','',
'Исчерпание native heap, oversized value, повреждение metadata/generation/policy и шесть publication crash points — ожидаемые отрицательные пробы. Незапланированных native OOM/abort в итоговой квалификации нет. В журнале сохранены read-only PowerShell parser error, исправление config в еще не запущенном benchmark harness и два неудачных запуска latency-wrapper: Python импортировал одноименный composition/proof.py и остановился на argparse до native вызовов. Путь импорта исправлен; неуспешных native samples эта ошибка не создала.','',
'Квалификация относится к **coarse component windows** конечной композиции. Post-run Rust assertion обнаруживает нарушение окна, но не предотвращает произвольное новое выделение; это не универсальный per-object ByteBudget. Platform headroom подтвержден наблюдениями, не теоремой о любом allocator/OS. Каждый reader process имеет отдельный лимит; общий лимит машины не заявляется. Частичный отказ spawn разобран по коду, но не инжектировался.','',
'Следующий обязательный мост G2/P05: потоковые крупные seed/cleanup/GC, demanded1M graphs и собственная квалификация новой CAS256 схемы при inventory1M→100M и фиксированном demand в 512 МиБ. Старый v9 масштаб не наследуется автоматически. После этого — G1/G4 coherence/causality, G5/G6 решения и общий G0 review. Namespace tuning остается замороженным, G3 generalized reuse — DEFER. Native Mac/ARM отложены владельцем.','',
'## Воспроизведение и доказательства','',
f"Независимый архивный аудит: **{s['checks']} проверок**. [REPLAY.md](REPLAY.md), [аудитор](audit.py), [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json), [Windows ZIP](evidence/windows.zip), [WSL ZIP](evidence/wsl.zip), [журнал действий](../activity/actions.jsonl). Большие БД и binaries сохранены на E:/E:-backed ext4.",'',
f"Windows b4 SHA256: `{w['binary_sha256']}`.",f"WSL b4 SHA256: `{l['binary_sha256']}`.",'']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
intro='> Новый этап: [общий бюджет CAS/AC/evaluator](budget/REPORT.md), RFC v0.36. b4: 10k интегрированных schedules на ОС, четыре RAM-профиля, same-process failure/retry, 320 итоговых измерений. Квалифицирован конечный admission; полный G2/G0 открыт.\n\n'
for name in ['research/REPORT.md','research/M0-GATES.md']:
    p=ROOT/name;t=p.read_text(encoding='utf-8');assert 'RFC v0.36' not in t;p.write_text(intro+t,encoding='utf-8',newline='\n')
p=ROOT/'README.md';t=p.read_text(encoding='utf-8').replace('Adapted RFC v0.35','Adapted RFC v0.36');anchor='- [P03 full-read gate';assert anchor in t;t=t.replace(anchor,'- [Shared RAM admission: ownership, cancellation and measured overhead](research/budget/REPORT.md), [replay](research/budget/REPLAY.md)\n'+anchor,1);p.write_text(t,encoding='utf-8',newline='\n')
p=ROOT/'docs/architecture/RFC-001.md';t=p.read_text(encoding='utf-8');assert '## 41.' not in t;t=t.replace('# RFC-001 v0.35','# RFC-001 v0.36',1).replace('Latest follow-up:','Previous follow-up:',1);at=t.index('Previous follow-up:');t=t[:at]+'Latest follow-up: [shared RAM admission in the minimal composition](../../research/budget/REPORT.md).\nSection 41 qualifies finite component reservations; the shared CAS scale bridge and full G2/G0 remain open.\n\n'+t[at:]
t+='''\n## 41. Shared RAM admission in the finite composition (v0.36)

b4 composes the immutable c3 SQLite CAS/AC/evaluator with pg1 reads and coarse
pre-admitted component windows. One ledger covers runtime, native SQLite,
Store/evaluator scratch, bounded worker stacks/queues/payloads and indivisible
values. SQLite uses its native hard heap limit; System allocator remains.
RAII encloses resource destruction, including worker join and retained buffers.
Inputs, metadata copies, directory enumeration and relocation diagnostics have
explicit bounds. See [ownership review](../../research/budget/OWNERSHIP.md).

Each host passed10k independent-model schedules,64 real contention rounds,
10k CAS I/O/subscriber/cancel schedules, all four64/128/256/512MiB RAM profiles
with same-process failure/retry, atomic boundary/oversize and native heap
exhaustion, plus34 composition crash/recovery/reader/GC groups. All-cancel
cleanup loop/join meets the original p99<=1s threshold. An additional1000
all-cancel requests per host also meet it using total native request time
through resource destruction, a conservative upper bound that includes
intermediate bookkeeping and even work preceding cancellation.
Five rotating paired blocks add160 measurements and32 warmups per host,
comparing enforced admission with the same binary's observe-only control.
Observed ratios and raw evidence are in the report; no speedup is required or
implied by the admission decision. Observe-only mode is not eligible for use.

Decision: qualify-b4-finite-composition-admission. Coarse windows plus independent
measured heap/native/RSS do not prove universal per-object allocator ownership.
The post-run Rust-envelope assertion detects, rather than prevents, an arbitrary
future bound violation. This result is limited to the reviewed finite path;
reader processes have separate budgets. Standalone legacy commands, namespace,
RocksDB and external action-process budgets are separate studies.

The remaining mandatory bridge is streamable1M work and new CAS256 inventory
1M->100M sparse-demand qualification, with disk quota independent of RAM.
Unchanged v9 evidence is retained by hash, not inherited by changed paths.
Full G2/G0/M0 stays open; G3 DEFER and the freeze on namespace tuning persist.
CAS-only artifacts, local AC and absence of an output base remain unchanged.
Native Mac/ARM is owner-deferred. This finite stress is not a24-hour soak.
''';p.write_text(t,encoding='utf-8',newline='\n')
for name in ['NEXT-G2.md','PLAN.md']:
    p=ROOT/'research/m0-closure'/name;t=p.read_text(encoding='utf-8');p.write_text('> Обновление v0.36: [b4 finite admission](../budget/REPORT.md) квалифицирован. Общий ledger, native hard limit и cancel/GC/retry proof выполнены в указанном ограниченном объеме. Следующий приоритет — streamable1M и CAS256 inventory1M→100M; прежние обязательства ниже сохраняются за пределами доказанного пути.\n\n'+t,encoding='utf-8',newline='\n')
print('Rendered report, RFC v0.36 and closure updates; full M0 remains incomplete.')
