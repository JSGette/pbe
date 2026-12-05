"""Render the diagnostic report from audited receipts; no new measurements."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
d=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'));assert d['status']=='pass'
lines=['# P04: куда уходит время exact lookup',
'', 'Дата: 2026-12-05. Ветка: `poc/m0-benchmarks-20261205`. Продолжение [масштабного исследования G2](../g2/REPORT.md).',
'', '**Диагностика завершена. В WSL около 97% суммарного времени acquire приходится на синхронизацию lease-файла и commit SQLite. Чтение и проверка одной корневой записи занимает около 10 мкс даже при 101 млн записей. Ускорение реализации в этом этапе не вносилось; порог P04 и M0 остаются открытыми.**',
'', 'Это полезный результат: стоимость горячего чтения не определяется обходом большого графа; основной расход локализован в протоколе защиты lifetime. Это дает конкретную гипотезу следующего PoC, но не доказывает, что стоимость можно убрать с сохранением гарантий.',
'', '## Метод и границы',
'', 'До измерений зафиксирован [протокол](PROTOCOL.md). Малый fixture содержит 2004 записи и корень глубины 1000; большой — 101 000 004 записи и корень глубины 1 000 000, база 12,58 GiB. Это две точки диагностики, а не новый изолированный эксперимент влияния глубины или объема.',
'', 'Windows: NTFS на E:, WD Blue SN570 NVMe. WSL2: ext4 в VHDX на том же E:. Матрицы выполнялись последовательно, без параллельных сборок, копирования и проверок хешей. Новые бинарники и Cargo target также на E:/ext4. Исходные опубликованные G2-базы не открывались для изменения: использованы отдельные копии; их сохранность проверена после измерений.',
'', 'Три варианта: `original` — неизменный опубликованный recovery-v2 reader; `control` — отдельный диагностический бинарник с таймерами выключенными; `probe` — тот же бинарник с таймерами включенными. По пять блоков с вращением порядка вариантов, 100 acquire/release на процесс, два fixture на каждой ОС: **6000 вызовов, 60 измеренных процессов**, дополнительно **12 отрицательных проверок отсутствующего context**. Каждый процесс заново открывает Store; внутри него 100 последовательных вызовов, включая первый. Сброс OS page cache не проводился.',
'', 'Rust 1.94.0, O3, fat LTO, один codegen unit, без incremental/debug, panic=abort, target-cpu=native. CFLAGS: Windows `/O2 /Ob3 /arch:AVX2`, WSL `-O3 -march=native -mtune=native`. [Windows build](results/windows-build-v1/build.json), [WSL build](results/wsl-build-v1/build.json) содержат команды, вывод компилятора, хеши и снимки исходников. Это настройки для данного хоста, а не переносимый бинарный baseline.',
'', 'Исходный Store не изменен. [Генератор](instrument.py) оборачивает операции точными таймерами в отдельной копии; [полный перечень замен](generated/instrumentation.json) сохраняется. Обратное применение замен восстанавливает исходный файл побайтно. Сохранены WAL/FULL, sync_all, mmap=0, cache 8 MiB, SQL, порядок операций и lease/GC. Существующие flush-вызовы сохранены; это не новая гарантия стойкости к отключению питания.',
'', '## Полное время и память',
'', 'p50 и p95 ниже рассчитаны по 500 последовательным вызовам на строку. Acquire включает BEGIN, binding lookup, создание/блокировку/запись/sync lease-файла, INSERT lease, чтение/проверку записи и COMMIT. Release измерен отдельно. Open/close Store, десериализация результата и процессный запуск не входят в эти два таймера. Память — медиана пика RSS пяти процессов с ACK-наблюдением; CPU — медиана CPU-time полного процесса, не одного вызова.',
'', '| ОС | Fixture | Вариант | Acquire p50 / p95, мс | Release p50 / p95, мс | RSS, MiB | CPU процесса, мс |',
'|---|---|---|---:|---:|---:|---:|']
for m in d['matrices']:
    for s in m['stats']:
        lines.append(f"| {m['host']} | {s['shape']} | {s['arm']} | {s['acquire_ms']['p50']:.4f} / {s['acquire_ms']['p95']:.4f} | {s['release_ms']['p50']:.4f} / {s['release_ms']['p95']:.4f} | {s['process_peak_rss_bytes']['p50']/2**20:.2f} | {s['process_cpu_ms']['p50']:.2f} |")
lines += ['', 'Original WSL снова не укладывается в 1 мс; Windows original укладывается в обеих строках. Диагностические варианты не используются для переоценки ранее опубликованного gate. Разница RSS между вариантами не является оптимизацией продукта: отдельный бинарник содержит другой набор модулей, а probe дополнительно хранит карты таймингов. Windows CPU на столь коротких процессах имеет грубую дискретность; по нему нельзя ранжировать варианты.',
'', '## Из каких операций складывается задержка',
'', 'Следующие значения относятся к probe. Доли вычислены как сумма времени стадии по всем 500 вызовам, деленная на сумму соответствующего внешнего таймера. Медианы и перцентили не складываются. Разница до 100% включает прочие операции и учет таймеров.',
'', '| ОС | Fixture | Sync lease p50, мс | Acquire commit p50, мс | Доля sync + commit в acquire | Record get p50, мкс | Release commit p50, мс | Доля commit в release |',
'|---|---|---:|---:|---:|---:|---:|---:|']
for m in d['matrices']:
    for shape in ('small','large'):
        acq={s['stage']:s for s in m['components'] if s['shape']==shape and s['operation']=='acquire_stages'}
        rel=next(s for s in m['components'] if s['shape']==shape and s['operation']=='release_stages' and s['stage']=='commit')
        lines.append(f"| {m['host']} | {shape} | {acq['file_sync']['ms']['p50']:.4f} | {acq['commit']['ms']['p50']:.4f} | {(acq['file_sync']['share_of_total']+acq['commit']['share_of_total'])*100:.2f}% | {acq['record_get']['ms']['p50']*1000:.2f} | {rel['ms']['p50']:.4f} | {rel['share_of_total']*100:.2f}% |")
lines += ['', 'Детализация всех 15 стадий для большого fixture (p50 / p95, мкс):',
'', '| Операция / стадия | Windows | WSL |', '|---|---:|---:|']
for op,names in [('acquire_stages',['begin','binding','file_create','file_lock','file_write','file_sync','lease_insert','record_get','commit']),('release_stages',['begin','lease_delete','commit','file_unlock','file_close','file_unlink'])]:
    for name in names:
        values=[]
        for m in d['matrices']:
            s=next(s for s in m['components'] if s['shape']=='large' and s['operation']==op and s['stage']==name)
            values.append(f"{s['ms']['p50']*1000:.2f} / {s['ms']['p95']*1000:.2f}")
        lines.append(f"| {op.replace('_stages','')} / {name} | {' | '.join(values)} |")
lines += ['', '## Влияние наблюдателя',
'', 'Сравнение парных медиан acquire+release внутри каждого блока; таблица показывает медиану и диапазон пяти отношений. Отрицательная разница отражает разброс/порядок запусков, а не ускорение от таймера. Ничего не вычитается из опубликованных задержек. Эти пять блоков — не пять независимых машин; доверительный интервал для популяции хостов не оценивался.',
'', '| ОС | Fixture | Сравнение | Медиана разницы | Min … max |', '|---|---|---|---:|---:|']
for m in d['matrices']:
    for s in m['overheads']:
        v=s['paired_cycle_median_fraction'];name='probe / control' if s['kind']=='timer' else 'control / original'
        lines.append(f"| {m['host']} | {s['shape']} | {name} | {v['p50']*100:+.2f}% | {v['min']*100:+.2f}% … {v['max']*100:+.2f}% |")
lines += ['', 'Для большого WSL fixture медианная разница probe/control составляет около +1,7%, control/original около +0,2%. Разброс остается существенным: точный overhead таймеров этим не установлен. Однако масштаб задержки порядка двух миллисекунд воспроизводится без инструментирования, а доминирующие операции независимо видны в syscall trace.',
'', '## Независимая syscall-проверка',
'', 'Неизменный original reader выполнялся в WSL последовательно без strace, под strace и снова без strace: по 100 вызовов на процесс. Три таких серии дают еще 900 вызовов, из них 300 под трассировщиком. Strace 6.8 установлен отдельно. Первоначальный вывод в `/mnt/c` заметно усилил observer effect; этот результат сохранен. Две опорные трассы писались в ext4 на E:. Трассы не являются latency benchmark.',
'', '| Серия | Acquire p50 до / под trace / после, мс | Sync lease: число / p50, мс | Sync WAL: число / p50, мс |', '|---|---:|---:|---:|']
for t in d['traces']:
    timing=t['timing'];lease=t['sync_calls']['lease_file'];wal=t['sync_calls']['wal']
    times=' / '.join(f"{timing[k]['lookup_ms']['p50']:.3f}" for k in ('before','trace','after'))
    lines.append(f"| [{t['folder']}](results/{t['folder']}/result.json) | {times} | {lease['count']} / {lease['duration_ms']['p50']:.3f} | {wal['count']} / {wal['duration_ms']['p50']:.3f} |")
lines += ['', 'В каждой полной трассе 100 sync lease-файлов, 202 sync WAL, один sync основной базы и один sync каталога/прочего дескриптора. В цикле есть file sync и acquire commit, затем release commit; дополнительные WAL/DB операции происходят при открытии/закрытии. Полный процесс и lookup-таймер имеют разные границы. Время syscall под strace содержит влияние наблюдателя и не подставляется в итоговый бюджет.',
'', '## Проверки и сохраненные данные',
'', f"[Независимый аудит](verify.py) выполнил **{d['audit_checks']} проверок**, статус pass. Проверены исходные raw stdout/команды, полнота матрицы и порядок вариантов, снимки исходников и хеши, корни, 100 record reads на процесс, точный SQL census, отрицательные misses, нулевой SQLite allocation после закрытия, счетчики и суммы стадий. Число проверок — инженерный учет, не статистическая достоверность.",
'', 'Во всех положительных вызовах ровно одно чтение записи; census: reads `bindings:4, records:5`, writes `leases:1`, denied `0`. Это счетчики авторизации SQL-доступа по колонкам, не число физических page I/O. Original подтверждает ноль обращений к SourceAPI; отдельный диагностический binary не содержит source-path API и не публикует выдуманный счетчик. После каждого fixture leases пуст, foreign_key_check пройден.',
'', '- [Аудированная сводка, все стадии/блоки/p99](results/summary.json), [Windows raw matrix](results/windows-matrix-v1/result.json), [WSL raw matrix](results/wsl-matrix-v1/result.json).',
'- [Побайтная архивация receipts](results/archive.json); исходные результаты не перезаписывались.',
'- [Сохранность Windows inputs](results/windows-inputs.json), [сохранность WSL inputs](results/wsl-inputs.json): исходные малые и большие G2-базы неизменны, новый binary соответствует build receipt, timing patch обратим.',
'- [Журнал каждого действия](../activity/actions.jsonl), включая неудачный read-only запрос несуществующего поля `compiler` в build receipt; правильное поле `environment` прочитано отдельно. Это не ошибка сборки или измерений.',
'- [Повторный запуск и проверка](REPLAY.md). Большие базы и бинарники сохранены на E:/ext4 по путям receipts, но не добавлены в Git. В репозитории есть протоколы, исходники, снимки и сырые результаты.',
'', '## Решение для M0',
'', 'Гипотеза «главное время уходит на durable lease publication» подтверждена для этого пути на данной машине. Гипотеза «тормозит чтение/обход 101 млн записей» не объясняет наблюдаемую задержку: обход запрещен точным census, чтение корня мало. File creation/lock/cleanup и прочие SQL операции не являются доминирующими в WSL.',
'', 'Из этих данных нельзя выбрать единственную причину различия Windows/WSL среди ext4, NTFS, VHDX, гипервизора, драйвера или политики flush. Физический SSD общий, но программные стеки различаются. Native Linux и Mac/ARM здесь не измерялись. Также не проверялись host power loss, контролируемый cold cache, конкурирующий GC в новом probe, P03 или P05. Предыдущие crash/GC receipts остаются самостоятельными доказательствами, не новыми результатами этого этапа.',
'', 'Следующий ограниченный PoC: амортизировать lease publication на bounded read session/пакет корней, сохраняя защиту GC, освобождение при смерти владельца, ошибки и отмену. Сравнить первую выдачу, единичный запрос и весь пакет с учетом ожидания/закрытия; не маскировать задержку первого запроса делением на размер пакета. До принятия нужны гонки GC/bind/release, процессная смерть и восстановление, а также бюджет памяти и pinning. Отключение sync или FULL не является принятой оптимизацией.',
'', 'Диагностическая ветка остановлена по критерию протокола: доминирующие операции найдены. **P04 latency на WSL, остальные обязательства G2 и [полная приемка M0](../M0-GATES.md) остаются незавершенными.**', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
print('Rendered REPORT.md from audited receipts')
