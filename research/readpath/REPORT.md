# P04: layout больших записей и lifetime локального читателя

2026-12-06. Windows x86_64 и Linux x86_64 в WSL, SSD E:, O3/LTO.

Найдены два независимых источника задержки exact hit: широкие строки
`WITHOUT ROWID` и запись durable lease при каждом локальном чтении.
Проверены ROWID-контроль и shared GC guard. У первоначального guard обнаружено
удержание WAL; короткая read-only транзакция устраняет этот эффект, сохраняя
защиту данных. **G2 и M0 остаются открытыми**: глобальная задержка GC требует
quota/backpressure и интеграции с pack-backed CAS, а остальные ворота M0 не исчезли.

На глубине 1M с 100M посторонних записей warm acquire p95 короткого guard:
**0.0334 мс Windows** и
**0.0098 мс WSL**.
Отношение p95 durable/short составляет **27.2× / 243.1×**.
Это сравнение одного standalone acquire внутри живого процесса; оно не является
ускорением полной сборки, Bazel или нового процесса. Release, open и полный
process wall показаны отдельно ниже.

## Доказательства и версии

[Windows archive](evidence/windows.zip), [WSL archive](evidence/wsl.zip), соседние
SHA-256 manifests, [summary.json](summary.json), [независимый audit](audit.py),
[replay](REPLAY.md), [журнал действий](../activity/actions.jsonl).
Аудит выполнил **199,649 проверок**, сверил
**2,587 native process receipts** и
**25,463 ответов чтения**
по всем версиям/контролям. Основная rp3 scale-серия содержит
**15,150 ответов**.

Финальный rp3 corpus: **108 сценариев на каждом хосте**, в том числе
64 реальные гонки admission/unbind/GC (32 на каждый epoch mode), два независимых
reader процесса, close/death, revocation, conflicts, corruption и missing records.
В этих реальных гонках admission успел завершиться
64/64 Windows и
64/64 WSL;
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

| Хост | Layout | Chunks | Acquire p50 ms | Integrity p50 ms | Операция p50 ms | Process read bytes/chars |
|---|---|---|---|---|---|---|
| windows | without-rowid | 0 | 7.7396 | 3.8525 | 8.0828 | 10562678 |
| windows | rowid | 0 | 1.3777 | 0.0452 | 1.7881 | 53348 |
| windows | without-rowid | 1 | 7.5584 | 3.8403 | 12.7720 | 17915226 |
| windows | rowid | 1 | 1.3697 | 0.0475 | 4.0150 | 1110114 |
| windows | without-rowid | 3 | 7.7566 | 3.9141 | 22.8908 | 33669516 |
| windows | rowid | 3 | 1.3566 | 0.0442 | 8.1730 | 3219550 |
| windows | without-rowid | 64 | 7.7636 | 3.8762 | 312.8984 | 487175154 |
| windows | rowid | 64 | 1.4558 | 0.0483 | 135.0945 | 67514340 |
| wsl | without-rowid | 0 | 5.3736 | 1.3034 | 6.4601 | 10573182 |
| wsl | rowid | 0 | 3.2000 | 0.0243 | 4.3087 | 63852 |
| wsl | without-rowid | 1 | 5.0022 | 1.1527 | 8.4483 | 17925730 |
| wsl | rowid | 1 | 3.2335 | 0.0231 | 6.1562 | 1120618 |
| wsl | without-rowid | 3 | 4.9472 | 1.1055 | 12.5803 | 33680020 |
| wsl | rowid | 3 | 3.3963 | 0.0239 | 9.6086 | 3230054 |
| wsl | without-rowid | 64 | 4.9235 | 1.1364 | 131.8601 | 487185658 |
| wsl | rowid | 64 | 3.3767 | 0.0251 | 110.6220 | 67524844 |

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

| Хост | Fixture | Mode | Acquire p50 ms | p95 ms | p99 ms | Операция p95 ms | Peak RSS MiB |
|---|---|---|---|---|---|---|---|
| windows | small | durable | 0.7475 | 0.9391 | 1.0249 | 1.3160 | 8.5000 |
| windows | small | epoch | 0.0265 | 0.0339 | 0.0566 | 0.0483 | 8.2578 |
| windows | small | epoch-short | 0.0276 | 0.0324 | 0.0448 | 0.0493 | 8.2617 |
| windows | chunks | durable | 0.7450 | 0.8870 | 1.0098 | 1.2412 | 8.6289 |
| windows | chunks | epoch | 0.0366 | 0.0441 | 0.0637 | 0.0602 | 8.3438 |
| windows | chunks | epoch-short | 0.0379 | 0.0454 | 0.0636 | 0.0614 | 8.4062 |
| windows | depth-1 | durable | 0.7303 | 0.8568 | 0.9420 | 1.2041 | 8.4922 |
| windows | depth-1 | epoch | 0.0265 | 0.0304 | 0.0551 | 0.0451 | 8.2539 |
| windows | depth-1 | epoch-short | 0.0274 | 0.0326 | 0.0595 | 0.0450 | 8.2656 |
| windows | depth-1000 | durable | 0.7502 | 0.9120 | 1.0045 | 1.2713 | 8.4961 |
| windows | depth-1000 | epoch | 0.0265 | 0.0314 | 0.0500 | 0.0432 | 8.2578 |
| windows | depth-1000 | epoch-short | 0.0274 | 0.0338 | 0.0540 | 0.0465 | 8.2578 |
| windows | depth-1000000 | durable | 0.7441 | 0.9073 | 1.1856 | 1.2753 | 8.5039 |
| windows | depth-1000000 | epoch | 0.0264 | 0.0300 | 0.0405 | 0.0434 | 8.2539 |
| windows | depth-1000000 | epoch-short | 0.0272 | 0.0334 | 0.0528 | 0.0459 | 8.2656 |
| wsl | small | durable | 2.0978 | 2.3217 | 2.4294 | 3.5057 | 14.2500 |
| wsl | small | epoch | 0.0058 | 0.0079 | 0.0332 | 0.0134 | 14.2500 |
| wsl | small | epoch-short | 0.0064 | 0.0081 | 0.0359 | 0.0133 | 14.2500 |
| wsl | chunks | durable | 2.1027 | 2.3775 | 3.0598 | 3.6036 | 14.5000 |
| wsl | chunks | epoch | 0.0133 | 0.0266 | 0.0453 | 0.0402 | 14.2500 |
| wsl | chunks | epoch-short | 0.0139 | 0.0212 | 0.0485 | 0.0308 | 14.2500 |
| wsl | depth-1 | durable | 2.0566 | 2.3222 | 2.5769 | 3.5210 | 14.2500 |
| wsl | depth-1 | epoch | 0.0059 | 0.0080 | 0.0315 | 0.0127 | 14.2500 |
| wsl | depth-1 | epoch-short | 0.0066 | 0.0135 | 0.0375 | 0.0201 | 14.2500 |
| wsl | depth-1000 | durable | 2.0737 | 2.3391 | 2.5981 | 3.5322 | 14.2500 |
| wsl | depth-1000 | epoch | 0.0058 | 0.0086 | 0.0312 | 0.0132 | 14.2500 |
| wsl | depth-1000 | epoch-short | 0.0066 | 0.0079 | 0.0421 | 0.0122 | 14.2500 |
| wsl | depth-1000000 | durable | 2.1291 | 2.3746 | 2.4815 | 3.5888 | 14.2500 |
| wsl | depth-1000000 | epoch | 0.0060 | 0.0069 | 0.0288 | 0.0121 | 14.2500 |
| wsl | depth-1000000 | epoch-short | 0.0068 | 0.0098 | 0.0447 | 0.0137 | 14.2500 |

RSS — максимум пика native процесса среди пяти блоков, включая ограниченный
буфер 100 diagnostic samples. Это не owner-complete ByteBudget; OS page cache,
Windows host cache и WSL VHD cache в RSS не входят. p95/p99 эмпирические;
одна машина/пять блоков не дают гарантию production tail или fleet confidence.

## Первый вызов и полный процесс на depth1M + unrelated100M

Пять первых вызовов — cache uncontrolled. Process wall/CPU включает все 100
acquire/consume/release, startup/open и диагностический вывод. Это не время
одного cold lookup; пять samples также не квалифицируют production p95.

| Хост | Mode | First acquire p50 ms | First max ms | Open p50 ms | 100-call process wall p50 ms | Process CPU p50 ms |
|---|---|---|---|---|---|---|
| windows | durable | 1.4863 | 1.9124 | 0.7029 | 118.1533 | 46.8750 |
| windows | epoch | 0.1233 | 0.1445 | 0.7244 | 11.1263 | 0.0000 |
| windows | epoch-short | 0.1219 | 0.1237 | 0.7059 | 11.3679 | 15.6250 |
| wsl | durable | 3.5774 | 3.9307 | 0.2913 | 336.3604 | 31.4460 |
| wsl | epoch | 0.0430 | 0.0650 | 0.2977 | 4.9537 | 3.8160 |
| wsl | epoch-short | 0.0436 | 0.0672 | 0.2944 | 5.0486 | 3.7770 |

Windows OS CPU имеет дискретность порядка 15,625 мс: нулевое значение не означает
отсутствие работы и не позволяет ранжировать близкие быстрые варианты.

## Выбранные chunks: полный consumer lifecycle

Пять свежих процессов на строку, cache uncontrolled; p95 здесь максимум пяти.
Root acquisition, выбранные chunks, generated-byte oracle, aggregate SHA-256 и
release включены в полную операцию. Необходимая приложению работа может быть иной;
в частности генерация эталонных bytes — проверка benchmark, не требование продукта.
Эта таблица сохраняет случаи, где стоимость payload доминирует над root lookup.

| Хост | Mode | Chunks/MiB | Acquire p50 ms | Операция p50 ms | Операция p95 ms | Peak RSS MiB |
|---|---|---|---|---|---|---|
| windows | durable | 0 | 1.4650 | 1.8315 | 1.9519 | 7.6250 |
| windows | durable | 1 | 1.6096 | 4.2490 | 4.7295 | 9.6289 |
| windows | durable | 3 | 1.5433 | 8.2438 | 10.0740 | 9.6328 |
| windows | durable | 64 | 1.4912 | 130.8152 | 166.7424 | 10.0078 |
| windows | epoch | 0 | 0.1526 | 0.1864 | 0.1980 | 7.5078 |
| windows | epoch | 1 | 0.1480 | 2.2366 | 2.3080 | 9.5000 |
| windows | epoch | 3 | 0.1435 | 6.2976 | 6.4109 | 9.5195 |
| windows | epoch | 64 | 0.1529 | 130.6886 | 132.1068 | 9.8906 |
| windows | epoch-short | 0 | 0.1449 | 0.1786 | 0.2046 | 7.4961 |
| windows | epoch-short | 1 | 0.1439 | 2.2617 | 2.3116 | 9.5117 |
| windows | epoch-short | 3 | 0.1492 | 6.3427 | 6.4294 | 9.5078 |
| windows | epoch-short | 64 | 0.1457 | 128.2828 | 129.3060 | 9.8984 |
| wsl | durable | 0 | 3.4910 | 4.5888 | 5.0328 | 13.5000 |
| wsl | durable | 1 | 3.4641 | 6.6004 | 9.1389 | 15.5977 |
| wsl | durable | 3 | 3.4497 | 9.9107 | 12.0383 | 15.5938 |
| wsl | durable | 64 | 3.4951 | 112.2958 | 159.9822 | 16.4883 |
| wsl | epoch | 0 | 0.0620 | 0.0808 | 0.0978 | 13.5000 |
| wsl | epoch | 1 | 0.0636 | 1.9551 | 1.9757 | 15.5938 |
| wsl | epoch | 3 | 0.0702 | 5.2636 | 5.3351 | 15.5898 |
| wsl | epoch | 64 | 0.0573 | 107.8316 | 108.3117 | 16.4922 |
| wsl | epoch-short | 0 | 0.0680 | 0.0865 | 0.0958 | 13.5000 |
| wsl | epoch-short | 1 | 0.0627 | 1.9535 | 2.0116 | 15.5938 |
| wsl | epoch-short | 3 | 0.0610 | 5.1894 | 5.3152 | 15.5898 |
| wsl | epoch-short | 64 | 0.0620 | 106.7049 | 108.5977 | 16.4922 |

## Guest cold

После checkpoint/fsync/posix_fadvise `mincore` подтвердил 0 resident pages перед
каждым из **30/30** WSL rp3 reads (пять на mode/fixture). Open измеряется отдельно.
Windows cold, Windows host/VHD/device cache остаются неквалифицированными.
При N=5 эмпирический p95 совпадает с максимумом.

| Хост | Fixture | Mode | N | Acquire p50 ms | Acquire p95/max ms | Операция p50 ms |
|---|---|---|---|---|---|---|
| wsl | small | durable | 5 | 3.7873 | 4.0076 | 4.8818 |
| wsl | small | epoch | 5 | 0.2228 | 0.2268 | 0.2438 |
| wsl | small | epoch-short | 5 | 0.2340 | 0.2353 | 0.2488 |
| wsl | chunks | durable | 5 | 4.5010 | 5.8464 | 5.6857 |
| wsl | chunks | epoch | 5 | 0.6795 | 0.7313 | 0.7049 |
| wsl | chunks | epoch-short | 5 | 0.6939 | 0.7456 | 0.7118 |

## Цена stalled reader: WAL и GC

После acquisition root unbound; writer публикует 32×1MiB неподвязанных blobs.
Проверено чтение удерживаемого child до release. Одинаковые byte counts получены
на обеих платформах; время GC/VACUUM сохранено в summary.

| Хост | Mode | Фаза | Records | DB bytes | WAL bytes | GC deferred |
|---|---|---|---|---|---|---|
| windows | durable | held-after-gc | 3 | 35737600 | 4293072 | False |
| windows | durable | released-after-gc | 0 | 35737600 | 0 | False |
| windows | durable | after-explicit-vacuum | 0 | 36864 | 0 | — |
| windows | epoch | held-after-gc | 35 | 2134016 | 34204272 | True |
| windows | epoch | released-after-gc | 0 | 35737600 | 0 | False |
| windows | epoch | after-explicit-vacuum | 0 | 36864 | 0 | — |
| windows | epoch-short | held-after-gc | 35 | 35737600 | 4284832 | True |
| windows | epoch-short | released-after-gc | 0 | 35737600 | 0 | False |
| windows | epoch-short | after-explicit-vacuum | 0 | 36864 | 0 | — |
| wsl | durable | held-after-gc | 3 | 35737600 | 4293072 | False |
| wsl | durable | released-after-gc | 0 | 35737600 | 0 | False |
| wsl | durable | after-explicit-vacuum | 0 | 36864 | 0 | — |
| wsl | epoch | held-after-gc | 35 | 2134016 | 34204272 | True |
| wsl | epoch | released-after-gc | 0 | 35737600 | 0 | False |
| wsl | epoch | after-explicit-vacuum | 0 | 36864 | 0 | — |
| wsl | epoch-short | held-after-gc | 35 | 35737600 | 4284832 | True |
| wsl | epoch-short | released-after-gc | 0 | 35737600 | 0 | False |
| wsl | epoch-short | after-explicit-vacuum | 0 | 36864 | 0 | — |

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
