"""Render the audited finite P04 report without altering raw receipts."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
summary=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'))
assert summary['status']=='pass' and len(summary['results'])==2
lines=['# G2 / P04: точное чтение корня на NVMe E:', '',
'Дата: 2026-12-05. **Проверка конечного exact-пути завершена; M0/G2 остаются открыты.**', '',
'В каждой системе построены 1 млн узлов цепочки и корни на глубине 1, 1 000 и 1 000 000. Измерения повторены без посторонних записей, с 10 млн и со 100 млн посторонних записей. Максимальная база содержит **101 000 004 записи и 1 000 005 ребер**. Идентификаторы корней одинаковы на Windows и WSL.', '',
'На каждую комбинацию глубины и размера базы приходится 100 запросов в отдельных процессах и 100 запросов в одном процессе. Всего на двух системах **3 600 измеренных lookup**, 1 818 измеренных запусков процесса, 12 ожидаемых отказов и дополнительные проверки восстановления. Малые пилоты исключены из этой статистики.', '',
'## Результат и границы', '',
'В успешном exact-пути считывается ровно одна immutable запись. Source API сообщает ноль попыток доступа. SQL authorizer разрешает только records/bindings/leases; во всех lookup одинаковый census: 4 чтения колонок bindings, 5 records, одна вставка leases, ноль запретов. Это счетчик обращений при подготовке SQL, **не количество физических чтений страниц**. Обход edges, freshness/dirty/refcount операции отсутствуют в этом пути; отдельные вымышленные native-счетчики для них не добавлялись.', '',
'Проверены отсутствующие context/label, отозванная binding, удаленный корень, поврежденные bytes и неверный тип. Все дают отказ; после восстановления исходной записи успешный lookup возвращается. SQLite quick_check, foreign_key_check, количество записей/ребер, независимые SHA-256 корней и выборка посторонних записей проверены вне измеряемого участка. Рекурсивный SQL-контроль отдельно проходит цепочку и подтверждает ее длину.', '',
'Store open и запуск процесса измерены отдельно. **OS cache не очищался**: restart означает новый процесс с неконтролируемым кэшем ОС. Порог <=5 мс для настоящего cold-cache этим экспериментом не квалифицирован. Теплый порог RFC <=1 мс оценивается без изменения после результатов; в теплую сотню включен первый запрос.', '',
'## Lookup: p50 / p95 / p99, мс', '',
'Время включает получение durable root lease, integrity check и commit. Освобождение lease измерено отдельно. Все квантили, open, release, CPU, RSS и SQLite allocator доступны в [summary.json](results/summary.json). Квантили p95/p99 — nearest rank; p50 — медиана.', '',
'| ОС | Посторонних записей | Глубина | Новый процесс: p50 / p95 / p99 | Теплый: p50 / p95 / p99 | Warm p95 <=1 мс |',
'|---|---:|---:|---:|---:|---|']
def triplet(q): return ' / '.join(f'{q[k]:.3f}' for k in ('p50','p95','p99'))
lines[4:4]=['**Теплый порог p95 <=1 мс:** '+ '; '.join(f"{r['host']} — {r['warm_proposal_passes']}/{r['warm_proposal_rows']} строк pass ({r['warm_proposal_status']})" for r in summary['results'])+'. Успешный аудит receipts не означает прохождение этого порога.','']
for result in summary['results']:
    for unrelated in (0,10000000,100000000):
        for depth in (1,1000,1000000):
            rows={x['arm']:x for x in result['stats'] if x['unrelated']==unrelated and x['depth']==depth}
            lines.append(f"| {result['host']} | {unrelated:,} | {depth:,} | {triplet(rows['restart']['lookup_ms'])} | {triplet(rows['warm']['lookup_ms'])} | {'pass' if rows['warm']['warm_p95_le_1ms'] else 'FAIL'} |")
lines += ['', '## Память и открытие максимальной базы', '',
'| ОС | Размер БД, ГиБ | Глубина | Open p95, мс | Пик RSS p50 / max, МиБ | SQLite peak p50, КиБ |',
'|---|---:|---:|---:|---:|---:|']
for result in summary['results']:
    for row in result['stats']:
        if row['unrelated']!=100000000 or row['arm']!='restart': continue
        q=row['peak_rss_bytes']; sq=row['sqlite_peak_bytes']
        lines.append(f"| {result['host']} | {result['db_bytes']/2**30:.2f} | {row['depth']:,} | {row['open_ms']['p95']:.3f} | {q['p50']/2**20:.2f} / {q['max']/2**20:.2f} | {sq['p50']/1024:.1f} |")
components=[]
for result in summary['results']:
    row=next(x for x in result['stats'] if x['unrelated']==100000000 and x['depth']==1000000 and x['arm']=='warm')
    components.append(f"{result['host']}: integrity/read {row['integrity_ms']['p50']*1000:.1f} мкс, leased lookup {row['lookup_ms']['p50']:.3f} мс, release {row['release_ms']['p50']:.3f} мс")
lines += ['', 'Для глубины 1M на максимальной базе медианы теплого пути: '+ '; '.join(components)+'.', '',
'Следующий диагностический шаг для непройденного порога — раздельно измерить lease-file sync, binding lookup и SQLite WAL/FULL commit, затем проверять варианты lifetime с теми же гарантиями GC. Нынешние таймеры отделяют чтение/проверку записи от остального acquire, но не устанавливают единственную причину разницы ОС.', '',
'RSS — пик процесса из ОС после native completion через существующий ACK observer. CPU на Windows имеет дискретность системного счетчика; ноль на коротком запросе не означает отсутствие работы. SQLite counters включают его allocator; они не суммируются с RSS. Это память точного reader, **не P05 evaluator**, и не доказательство общего ByteBudget всех компонентов.', '',
'## Условия и воспроизводимость', '',
'Windows: NTFS на E:, WD Blue SN570 NVMe. WSL: ext4 в E:\\WSL\\Ubuntu\\ext4.vhdx, тот же SSD; его виртуальная емкость увеличена штатной командой WSL до 512 GB после проверки отсутствия пользовательских задач. Первые попытки resize получили busy-VHD и сохранены в журнале; после остановки idle WSL команда завершилась успешно. Прогоны Windows/WSL выполнены последовательно. Старые измерения на C: не являются парой для заявления об ускорении алгоритма.', '',
'Повторно использованы неизмененные normal pbe-slice из recovery build-v2, с SHA бинарников и снимками исходников. Профиль Rust: O3, fat LTO, один codegen unit, native CPU. C SQLite: записанные /O2 /Ob3 /arch:AVX2 на Windows и -O3 -march=native -mtune=native на Linux. Нового Rust-кода в этой работе нет.', '',
'Python создает канонические native record identities и одинаковую схему SQLite WAL/FULL. Подготовка использует отдельные staging DB, дисковую сортировку и cache 256 MiB; измеряемый Store устанавливает собственный cache 8 MiB/mmap=0. Время подготовки не является результатом P03, а ее память не включена в RSS reader. Крупные БД и staging остаются на выбранном SSD; в Git публикуются генератор, протокол, исходные receipts и снимки исходников.', '',
f"Независимый read-only audit: **{summary['audit_checks']:,} проверок**. Он связывает result.json с сырыми stdout/commands, проверяет frozen source hashes, census, ошибки и полноту матрицы. Пилот имеет отдельный [audit](results/pilot-audit.json).", '',
'После завершения всех измерений потоково вычислены SHA-256 сохраненных БД: [Windows](results/windows-fixture.json), [WSL](results/wsl-fixture.json). Это идентификация физических файлов после теста; логическое равенство корней проверяется отдельно.', '',
'## Что закрыто и что осталось', '',
'Получено native-доказательство постоянного числа semantic/SQL обращений для маленького корня на глубине до 1M и при 100M unrelated inventory. Open/lookup не загружают весь граф. Это узкий структурный результат P04, не объявление pass всего P04 или G2.', '',
'P04 еще требует применимые large/chunked-value, cold-cache, relocation и полную композицию lifetime/policy. Здесь не собраны физические DB page I/O counters и полная стоимость production-публикации: Python-подготовка их не заменяет. Отдельно нужны P03 lifecycle SQLite/RocksDB под равными семантикой и бюджетом, P05 sparse/deep/wide evaluator, cancellation/fairness и его учет памяти. Сохраняются другие G1/G4/G5/G6, решение G3, applicable stress, 24h soak и G0 review; см. [ведомость M0](../M0-GATES.md).', '',
'[Протокол](PROTOCOL.md) · [Replay](REPLAY.md) · [Windows receipts](results/windows-scale-v1/result.json) · [WSL receipts](results/wsl-scale-v1/result.json) · [Журнал действий](../activity/actions.jsonl)', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
print('rendered G2 report from audited summary')
