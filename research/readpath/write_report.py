"""Render the audited readpath findings, including costs and negative attempts."""
import json
from pathlib import Path
HERE=Path(__file__).parent
s=json.loads((HERE/'summary.json').read_text(encoding='utf-8'));hosts=s['hosts']
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+ '|'.join('---' for _ in headers)+'|\n'+''.join('| '+' | '.join(map(str,row))+' |\n' for row in rows)
def f(v):return f'{v:.4f}'
layout=[];warm=[];first=[];cold=[];retention=[];chunks=[]
for host,h in hosts.items():
    for r in h['layout']:
        layout.append([host,r['layout'],r['chunks'],f(r['acquire_p50_ms']),f(r['integrity_p50_ms']),f(r['total_p50_ms']),r['read_bytes'] if host=='windows' else r['read_chars']])
    for r in h['primary_scale']:
        v=r['warm'];warm.append([host,r['shape'],r['mode'],f(v['acquire_p50_ms']),f(v['acquire_p95_ms']),f(v['acquire_p99_ms']),f(v['total_p95_ms']),f(r['rss_max_mib'])])
        if r['shape']=='depth-1000000':first.append([host,r['mode'],f(r['first']['acquire_p50_ms']),f(r['first']['acquire_max_ms']),f(r['open_p50_ms']),f(r['process_wall_p50_ms']),f(r['os_cpu_p50_ms'])])
    for r in h['guest_cold']:cold.append([host,r['shape'],r['mode'],r['n'],f(r['acquire_p50_ms']),f(r['acquire_p95_ms']),f(r['total_p50_ms'])])
    for r in h['fresh_chunks']:chunks.append([host,r['mode'],r['chunks'],f(r['acquire_p50_ms']),f(r['total_p50_ms']),f(r['total_p95_ms']),f(r['rss_max_mib'])])
    for r in h['retention']:
        if r['phase'] in ['held-after-gc','released-after-gc','after-explicit-vacuum']:
            retention.append([host,r['mode'],r['phase'],r['records'],r['sizes'][''],r['sizes']['-wal'],r.get('gc',{}).get('deferred','—')])
main={h:{r['mode']:r for r in x['primary_scale'] if r['shape']=='depth-1000000'} for h,x in hosts.items()}
ratios={h:v['durable']['warm']['acquire_p95_ms']/v['epoch-short']['warm']['acquire_p95_ms'] for h,v in main.items()}
text=f'''# P04: layout больших записей и lifetime локального читателя

2026-12-06. Windows x86_64 и Linux x86_64 в WSL, SSD E:, O3/LTO.

Найдены два независимых источника задержки exact hit: широкие строки
`WITHOUT ROWID` и запись durable lease при каждом локальном чтении.
Проверены ROWID-контроль и shared GC guard. У первоначального guard обнаружено
удержание WAL; короткая read-only транзакция устраняет этот эффект, сохраняя
защиту данных. **G2 и M0 остаются открытыми**: глобальная задержка GC требует
quota/backpressure и интеграции с pack-backed CAS, а остальные ворота M0 не исчезли.

На глубине 1M с 100M посторонних записей warm acquire p95 короткого guard:
**{f(main['windows']['epoch-short']['warm']['acquire_p95_ms'])} мс Windows** и
**{f(main['wsl']['epoch-short']['warm']['acquire_p95_ms'])} мс WSL**.
Отношение p95 durable/short составляет **{ratios['windows']:.1f}× / {ratios['wsl']:.1f}×**.
Это сравнение одного standalone acquire внутри живого процесса; оно не является
ускорением полной сборки, Bazel или нового процесса. Release, open и полный
process wall показаны отдельно ниже.

## Доказательства и версии

[Windows archive](evidence/windows.zip), [WSL archive](evidence/wsl.zip), соседние
SHA-256 manifests, [summary.json](summary.json), [независимый audit](audit.py),
[replay](REPLAY.md), [журнал действий](../activity/actions.jsonl).
Аудит выполнил **{s['audit_checks']:,} проверок**, сверил
**{sum(v['process_receipts'] for v in hosts.values()):,} native process receipts** и
**{sum(v['verified_read_responses'] for v in hosts.values()):,} ответов чтения**
по всем версиям/контролям. Основная rp3 scale-серия содержит
**{sum(v['primary_responses'] for v in hosts.values()):,} ответов**.

Финальный rp3 corpus: **108 сценариев на каждом хосте**, в том числе
64 реальные гонки admission/unbind/GC (32 на каждый epoch mode), два независимых
reader процесса, close/death, revocation, conflicts, corruption и missing records.
В этих реальных гонках admission успел завершиться
{hosts['windows']['race_admitted']}/{hosts['windows']['race_total']} Windows и
{hosts['wsl']['race_admitted']}/{hosts['wsl']['race_total']} WSL;
и miss, и успешное удержание имеют допустимый результат.
Отдельно 10k seeds конечной двухшаговой модели с 2M assertions на хост.
Это одинаковый набор seeds на двух платформах, не 20k независимых моделей,
не exhaustive model checking и не замена процессным тестам.

rp1 вводит long epoch; rp2 добавляет raw root/label для старого большого fixture;
rp3 сравнивает durable, long epoch и short epoch в одном бинарнике.
Базовый Store и canonical identity не менялись; его SHA-256
`a434f8ed2787cfbb6ab4611c60a67c90ffef2f9b052a5538376697f24f079ecc`.
Все source snapshots, Cargo.lock, compiler output и binary hashes сохранены.
Нативные Mac/ARM отложены владельцем.

## A. Физический layout при неизменном коде и lease

[Протокол](PROTOCOL.md) зафиксирован до измерений. Один старый v9 binary,
одинаковые 64×1MiB chunks и manifest, WAL/FULL, mmap=0, cache=8MiB,
fsync lease-файла и транзакционные acquire/release. Только таблица `records`
меняется с WITHOUT ROWID на ROWID + уникальный индекс ID. `NOT NULL` указан
явно, чтобы сохранить ограничение старого primary key. Это новые disposable
fixtures, а не миграция пользовательского кеша.

Root в обоих layouts/хостах:
`538c7bf19c799eb7079ae2406e9e32a6b7785369873202d3576b38a214596e12`.
Python независимо проверяет canonical RecordId и SHA-256 payload; SQLite
integrity/FK checks проходят перед timings. Пять блоков со сменой порядка.
Свежие процессы имеют **cache uncontrolled**, это не гарантированный warm/cold.

{table(['Хост','Layout','Chunks','Acquire p50 ms','Integrity p50 ms','Операция p50 ms','Process read bytes/chars'],layout)}
Windows bytes — процессный счетчик file read bytes, WSL chars — read syscall
characters; они не равны физическим SSD bytes. WSL storage read_bytes в этой
серии равен нулю вследствие кеша. Тем не менее одинаковый бинарник и смена только
layout дают причинное свидетельство лишнего чтения широкого индекса:
root-only Windows 10,562,678 → 53,348 bytes, integrity 3.8525 → 0.0452 мс.
Прежний SQL authorizer считал логические обращения, поэтому этот эффект не был
виден в `record_reads=1`. Точная стоимость отдельных внутренних SQLite btree
операций не профилировалась. Результат поддерживает компактный каталог/locators,
но не выбирает окончательную CAS-схему и не пересматривает P03 backend decision.

## B/C. Три вида временного reader lifetime

- `durable`: неизменный per-root lease — файл, lock, sync, INSERT/DELETE и commits.
- `epoch`: общий shared kernel lock на неизменяемом gate inode плюс read transaction
  на всё потребление. GC берет exclusive lock или возвращает `deferred`.
- `epoch-short`: тот же guard на всё потребление; read-only transaction заканчивается
  сразу после точной проверки binding/admission/root. Дальше используются immutable
  RecordId; shared guard препятствует GC. Отдельной записи lease на каждый hit нет.

[Stage B protocol](EPOCH-PROTOCOL.md) и [Stage C protocol](SHORT-EPOCH-PROTOCOL.md)
разделяют исходную гипотезу и поправку после измеренного удержания WAL.
Это временное владение живого локального процесса. Смерть процесса освобождает
guard; он не является persistent user reference, resumable pin или remote lease.
Durable публикация records/edges/bindings остаётся WAL/FULL и не менялась.
Revocation закрывает новый admission, но существующий consumer может закончить.

Все destructive GC/relocation actors обязаны соблюдать один gate и одну
каноническую cache identity. Gate не удаляется/не заменяется при живых участниках.
Данный prototype поддерживает отдельный disposable cache; смешивание с legacy
GC, aliases/hardlinks путей, distributed FS и production pack relocation не
квалифицированы. При contention новый acquire получает явный busy/error;
поведение под непрерывной GC-нагрузкой здесь не ранжировалось.

## Warm acquire, полная операция и память

Пять процессов ×100 вызовов для каждой строки. Первый вызов отделен;
warm таблица содержит 495 наблюдений (5×99). Между вызовами guard полностью
освобождается: это не batching нескольких root в один pin. Порядок трёх modes
ротируется по блокам. First, per-block p95, OS CPU/I/O и все raw samples сохранены.
Межхостовые performance wrapper интервалы строго последовательны; большие
fixture копируются и хешируются до timed цикла, оригиналы не изменялись.

`small` — небольшой root с одним 1MiB child, `chunks` — manifest64×1MiB,
оба ROWID. `depth-*` — прежняя WITHOUT ROWID база с компактными metadata,
100M посторонних записей и требуемой глубиной. Полное время операции включает
consume/checksum и release; acquire включает gate/lock/admission/integrity,
а для short mode также COMMIT read-only transaction.

{table(['Хост','Fixture','Mode','Acquire p50 ms','p95 ms','p99 ms','Операция p95 ms','Peak RSS MiB'],warm)}
RSS — максимум пика native процесса среди пяти блоков, включая ограниченный
буфер 100 diagnostic samples. Это не owner-complete ByteBudget; OS page cache,
Windows host cache и WSL VHD cache в RSS не входят. p95/p99 эмпирические;
одна машина/пять блоков не дают гарантию production tail или fleet confidence.

## Первый вызов и полный процесс на depth1M + unrelated100M

Пять первых вызовов — cache uncontrolled. Process wall/CPU включает все 100
acquire/consume/release, startup/open и диагностический вывод. Это не время
одного cold lookup; пять samples также не квалифицируют production p95.

{table(['Хост','Mode','First acquire p50 ms','First max ms','Open p50 ms','100-call process wall p50 ms','Process CPU p50 ms'],first)}
Windows OS CPU имеет дискретность порядка 15,625 мс: нулевое значение не означает
отсутствие работы и не позволяет ранжировать близкие быстрые варианты.

## Выбранные chunks: полный consumer lifecycle

Пять свежих процессов на строку, cache uncontrolled; p95 здесь максимум пяти.
Root acquisition, выбранные chunks, generated-byte oracle, aggregate SHA-256 и
release включены в полную операцию. Необходимая приложению работа может быть иной;
в частности генерация эталонных bytes — проверка benchmark, не требование продукта.
Эта таблица сохраняет случаи, где стоимость payload доминирует над root lookup.

{table(['Хост','Mode','Chunks/MiB','Acquire p50 ms','Операция p50 ms','Операция p95 ms','Peak RSS MiB'],chunks)}
## Guest cold

После checkpoint/fsync/posix_fadvise `mincore` подтвердил 0 resident pages перед
каждым из **30/30** WSL rp3 reads (пять на mode/fixture). Open измеряется отдельно.
Windows cold, Windows host/VHD/device cache остаются неквалифицированными.
При N=5 эмпирический p95 совпадает с максимумом.

{table(['Хост','Fixture','Mode','N','Acquire p50 ms','Acquire p95/max ms','Операция p50 ms'],cold)}
## Цена stalled reader: WAL и GC

После acquisition root unbound; writer публикует 32×1MiB неподвязанных blobs.
Проверено чтение удерживаемого child до release. Одинаковые byte counts получены
на обеих платформах; время GC/VACUUM сохранено в summary.

{table(['Хост','Mode','Фаза','Records','DB bytes','WAL bytes','GC deferred'],retention)}
Long epoch удержал **34,204,272** WAL bytes. Short epoch позволил checkpoint и
оставил **4,284,832** WAL bytes, близко к **4,293,072** durable control.
При этом обе epoch-схемы удерживают все 35 records до release; per-root durable
lease позволяет убрать 32 unrelated garbage records сразу. Следовательно,
short transaction устраняет удержание snapshot, **но не глобальную задержку GC**.
Зависший consumer способен задержать сборку мусора неограниченно; без disk quota
и admission/backpressure данный вариант не должен становиться default.

После release GC удаляет строки, checkpoint освобождает WAL. Сам DB file
остаётся 35,737,600 bytes; отдельный VACUUM уменьшает его до 36,864 bytes.
Row reclaim, reusable free pages и возврат файла ОС — разные операции.
Не следует называть быстрый release постоянным временем полного освобождения места.

## Ошибки harness и прозрачность журнала

- Первый Stage A Python oracle использовал неверное смещение payload после
  16-byte header. Native проверки прошли, campaign остановилась на первом chunk.
  Исправленная полная v2 серия независима; первый script и receipts сохранены.
- Первый WSL interactive observer обращался к `/proc/PID/io` после выхода holder
  без ACK. Исправлен только интерактивный reader; benchmark ACK/OS observer не менялся.
  Неудачная попытка и полный последующий corpus сохранены.
- Audit выявил одну усеченную запись начала read-only inspection при одновременной
  Windows append. Native benchmark receipts не повреждены. Полный исходный журнал
  [сохранён](../activity/recovery/readpath-20261206/original-actions.jsonl.gz),
  [реконструкция](../activity/recovery/readpath-20261206/reconstruction.json) явно
  основана на полном exec tool response; остальные bytes не изменены.
  Logger теперь сериализует запись OS lock. На каждом из двух хостов восемь
  реальных writers записали 1600 длинных UTF-8 строк без потерь. Audit проверяет
  [Windows proof](journal-proof.json), [WSL proof](journal-proof-wsl.json) и
  compressed raw journals: [Windows](evidence/journal-stress.jsonl.gz),
  [WSL](evidence/journal-stress-wsl.jsonl.gz).

## Решение для RFC и оставшаяся работа

Разделять компактный lookup index и крупные payload; проверять physical/page I/O
отдельно от semantic record census. Исследовать process-scoped temporary reader
ownership без durable write на каждый hit; lifetime SQLite snapshot не должен
автоматически совпадать с lifetime consumer. Сохранить короткую transaction +
guard как следующий кандидат, а long snapshot — как измеренный отрицательный контроль.

CAS и локальный AC по умолчанию, отсутствие output base и source tree через CAS
остаются в концепции. Это исследование не добавляет product output directories.
Следующий обязательный шаг — bounded retention/admission quota и более узкое
pinning вместе с pack relocation, recovery и concurrent GC. Не закрыты полный
owner accounting, Windows/device cold, power-loss и прочие
[критерии M0](../M0-GATES.md). Исходный durable baseline по-прежнему имеет свой
latency miss; быстрый отдельный prototype не превращает весь P04/G2 в pass.
'''
(HERE/'REPORT.md').write_text(text,encoding='utf-8',newline='\n')
print(json.dumps({'report_bytes':len(text.encode()),'deep_acquire_p95_ms':{h:{m:r['warm']['acquire_p95_ms'] for m,r in values.items()} for h,values in main.items()},'ratios':ratios,'short_cold':[dict(host=h,**r) for h,x in hosts.items() for r in x['guest_cold'] if r['mode']=='epoch-short']}))
