"""Render complete bounded-session findings from the audited matrix."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent;d=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'));assert d['status']=='pass'
lines=['# Сессионный lease: повторные чтения одного корня',
'', 'Дата: 2026-12-05. Ветка: `poc/m0-benchmarks-20261205`. Продолжение [диагностики lease/commit](../lease-cost/REPORT.md).',
'', '**PoC завершен на Windows и WSL: 32 сценария корректности, 160 измеренных процессов и 44 440 запросов. Для пакета из 1000 чтений одного корня в базе со 101 млн записей медиана парного ускорения полного пакета — 91,4× на Windows и 193,7× в WSL. Единичный запрос не получил устойчивого выигрыша. Первый ответ остается дорогим; standalone P04 latency, G2 и M0 не закрыты.**',
'', 'Решение: сохранить scoped one-root session как экспериментальный вариант явного read-handle lifecycle. Эти результаты не являются ускорением произвольной сборки, сравнением с Bazel или доказательством быстрого первого доступа к множеству разных корней.',
'', '## Что изменено',
'', 'Добавлен отдельный [ReadSession](session.rs), который заимствует Store эксклюзивно и владеет одним существующим durable lease. Первый запрос вызывает исходный Store::acquire. Каждый следующий снова проверяет admitted binding, совпадение root ID и целостность самой записи. Никакого кеша готового результата в Session нет. Удаленный/отозванный binding запрещает следующее чтение; другой root после rebind требует новой сессии.',
'', 'Допуск запроса линеаризуется на SELECT binding. Если binding удален после этого SELECT, уже допущенное чтение может завершиться под защитой lease; следующий запрос получает ошибку. Закрытие явно вызывает исходный release; Drop пытается сделать то же самое. Ошибка в Drop не возвращается вызывающему коду: незавершенный cleanup остается существующему механизму recovery. Для наблюдения ошибок закрытия следует использовать явный close.',
'', 'Store, схема, acquire/release/GC и Cargo dependencies не изменены. Сохранены WAL/FULL, sync_all, mmap=0 и SQLite cache 8 MiB. Новый бинарник содержит обычный baseline и session-вариант, поэтому сравнение не смешивает разные исполняемые файлы. Сборка: Rust 1.94.0, O3, fat LTO, один codegen unit, target-cpu=native, CFLAGS Windows `/O2 /Ob3 /arch:AVX2`, WSL `-O3 -march=native -mtune=native`.',
'', 'Сессия разрешает 1..1024 запроса, включая первый, и закрепляет один корень. Это ограничение числа запросов/корней, а не времени простоя или размера транзитивно достижимого графа. Живой владелец может удерживать всю достижимую closure до close/смерти. Idle timeout, multi-root, общий бюджет больших значений и production API этим PoC не реализованы.',
'', '## Метод',
'', 'До измерений зафиксирован [протокол](PROTOCOL.md). Малый fixture: 2004 записи, глубина 1000. Большой: 101 000 004 записи, глубина 1 000 000, 12,58 GiB. Использованы проверенные SHA копии оригинальных G2-баз. Две точки одновременно различаются глубиной и inventory, поэтому это не изолированное причинное сравнение этих параметров.',
'', 'Все новые compiler targets, binaries и тестовые/измерительные базы находятся на E: NVMe WD Blue SN570: Windows NTFS; WSL ext4 в VHDX на E:. Матрицы Windows и WSL запускались последовательно. Корректность проверена до timing; копирование и хеширование исключены из измеряемых интервалов. OS page cache не сбрасывался.',
'', 'Для каждой ОС/fixture/размера пакета 1, 10, 100, 1000 выполнено пять блоков, порядок baseline/session меняется между блоками. Store и процесс новые для каждого пакета. Baseline делает N acquire и N release; Session — один acquire, N−1 повторных проверенных чтений и один release. Запросы синтетические и последовательные, все обращаются к одному context/label/root. Пять блоков на одной машине не дают независимых репликаций по хостам.',
'', 'Response API time измерен до освобождения lease и включает установку SQL authorizer и сам acquire/read; отдельный lookup_ns имеет прежние внутренние границы. Полный batch включает все запросы, release, общую проверку JSON/результата и сбор измерительных samples. Store open/close, сериализация отчета и запуск процесса в batch не входят; их стоимость опубликована отдельно. Это не готовый API сервиса с сетевой задержкой.',
'', '## Полная стоимость пакета',
'', 'Времена — медианы пяти пакетов; ускорение — медиана пяти парных отношений baseline/session, поэтому оно может отличаться от отношения двух медиан. В диапазоне показаны min/max пяти пар. Данные не скорректированы вычитанием observer overhead.',
'', '| ОС | Fixture | Запросов | Baseline batch, мс | Session batch, мс | Парное ускорение | Min … max |', '|---|---|---:|---:|---:|---:|---:|']
for m in d['matrices']:
    for pair in m['pairs']:
        shape=pair['shape'];count=pair['count'];s={v['mode']:v for v in m['stats'] if v['shape']==shape and v['count']==count};q=pair['paired_batch_speedup']
        lines.append(f"| {m['host']} | {shape} | {count} | {s['baseline']['batch_ms']['p50']:.3f} | {s['session']['batch_ms']['p50']:.3f} | {q['p50']:.2f}× | {q['min']:.2f} … {q['max']:.2f}× |")
lines += ['', '## Первый ответ и последующие чтения',
'', 'Все строки большого fixture. Первый ответ: p50 / p95 по пяти процессам; p95 при n=5 равен максимуму и не является надежной оценкой хвоста. Повторные ответы: p50 / p95 по 5×(N−1) последовательным чтениям. При N=1 их нет. Значения первого ответа включают первый доступ после открытия Store, поэтому их нельзя подменять прежним warm p95 из [G2](../g2/REPORT.md).',
'', '| ОС | Запросов | Вариант | Первый ответ p50 / p95, мс | Повторный ответ p50 / p95, мкс | Сумма release p50, мс |', '|---|---:|---|---:|---:|---:|']
for m in d['matrices']:
    for s in m['stats']:
        if s['shape']!='large':continue
        first=s['first_response_ms'];repeat=s['subsequent_response_us'];repeat_text='—' if repeat is None else f"{repeat['p50']:.2f} / {repeat['p95']:.2f}"
        lines.append(f"| {m['host']} | {s['count']} | {s['mode']} | {first['p50']:.3f} / {first['p95']:.3f} | {repeat_text} | {s['release_total_ms']['p50']:.3f} |")
lines += ['', 'При N=1000 session повторный ответ p95 равен 6,1 мкс на Windows и 4,736 мкс в WSL. Это горячее повторное чтение с уже живым pin, а не независимое получение нового durable lease. Первый ответ в той же строке остается около 1,54 мс / 5,37 мс соответственно. Его нельзя уменьшать делением на N или объявлять исходный порог ≤1 мс пройденным.',
'', 'При N=1 диапазоны парных отношений пересекают 1 на обеих ОС/fixture; устойчивый выигрыш не установлен. Это ожидаемо для механизма, который сохраняет исходную первую публикацию и только переиспользует ее.',
'', '## Процессная стоимость и память',
'', 'Ниже медианы пяти процессов на большом fixture. Native включает open, работу и close до формирования итоговой строки; OS completion измеряется до получения JSON наблюдателем и включает старт процесса/сериализацию. ACK удерживает процесс для OS RSS. CPU — полный процесс, не отдельный запрос; короткие Windows процессы имеют грубую дискретность учета.',
'', '| ОС | N | Вариант | Open / close, мс | Native, мс | OS completion, мс | CPU, мс | Peak RSS, MiB |', '|---|---:|---|---:|---:|---:|---:|---:|']
for m in d['matrices']:
    for s in m['stats']:
        if s['shape']!='large':continue
        lines.append(f"| {m['host']} | {s['count']} | {s['mode']} | {s['open_ms']['p50']:.3f} / {s['close_ms']['p50']:.3f} | {s['native_ms']['p50']:.3f} | {s['os_completion_ms']['p50']:.3f} | {s['os_cpu_ms']['p50']:.2f} | {s['os_rss_mib']['p50']:.2f} |")
lines += ['', 'При N=1000 session занимает примерно 11,89 MiB Windows / 10,25 MiB WSL против 13,31 / 11,50 MiB baseline. Это память всего измерительного процесса. Harness сохраняет O(N) JSON-счетчики/тайминги, а baseline содержит дополнительную карту writes и N release-значений. Поэтому разница не доказывает такое же снижение памяти production engine. Одна Session хранит только данные одного pin и счетчик; данные записи освобождаются после обработки. Большие значения и строгий общий ByteBudget не проверялись. Полная сводка содержит и малый fixture.',
'', '## Корректность и отрицательные случаи',
'', 'На каждой ОС 16 сценариев и 1081 runtime assertion. Они используют небольшие отдельные базы; это не многомиллионный GC stress. Python независимо вычисляет идентификаторы детерминированных корней. Во всех cleanup проверяются нулевые counts, отсутствие orphan-файлов, integrity_check и foreign_key_check.',
'', '| Сценарий | Проверяемое поведение | Windows / WSL |', '|---|---|---|',
'| ordinary_close / ordinary_drop | Чтение и освобождение владельца двумя путями | pass / pass |',
'| request_cap / invalid_limit / maximum_limit | Лимит исчерпан, 1025 отвергнуто, 1024 чтения допустимы | pass / pass |',
'| missing_context | Новая сессия не возникает без binding | pass / pass |',
'| admission_revoke / admission_unbind | Новые запросы и новая сессия отвергнуты; существующий pin защищен до cleanup | pass / pass |',
'| rebound_root | Старый session не возвращает новый root без reacquire | pass / pass |',
'| corrupt_record | Повторное чтение проверяет integrity, ошибка закрывает тестовую сессию | pass / pass |',
'| admitted_unbind_gc | Unbind и GC между SELECT admission и get не удаляют закрепленный root/child; допущенный read успешен, следующий отвергнут | pass / pass |',
'| cancel_after_admission | Отмена на IPC-барьере освобождает session | pass / pass |',
'| kill_committed_owner | Принудительная смерть процесса; GC восстанавливает lease и удаляет unbound closure | pass / pass |',
'| kill_before_commit | Exit failpoint после создания lock-файла; SQL rollback, orphan cleanup | pass / pass |',
'| two_owners | Смерть одного владельца не удаляет closure второго; после последнего close GC собирает ее | pass / pass |',
'| concurrent_gc_reads | Три отдельных GC-процесса и 300 чтений живой сессии | pass / pass |',
'', 'Последний сценарий проверяет конкурентный запуск без гарантии перекрытия каждой конкретной пары syscalls; точный опасный порядок отдельно задан барьером admitted_unbind_gc. Это конечные трассы, не exhaustive/model-check proof. Power loss, network-filesystem locking и длительный soak не выполнялись.',
'', f"[Независимый offline audit](verify.py): **{d['audit_checks']} проверок**, pass. Проверены raw stdout/IPC, хеши источников и компиляции, совпадение бинарника correctness/benchmark, матрица/порядок, одинаковые корни и data hashes, все record reads и границы времен. Число проверок не является статистическим уровнем доверия.",
'', 'Первый/baseline SQL census: reads `bindings:4, records:5`, writes `leases:1`; повторный session: reads `bindings:4, records:4`, writes `{}`; denied `0`. По одному record get на запрос. Authorizer запрещает writes/edges в повторном пути; импортированный код не содержит SourceAPI. Census считает доступы к колонкам, а не физические page I/O. После каждого performance fixture leases пуст и FK check пройден.',
'', '## Данные, ошибки и воспроизводимость',
'', '- [Полная статистика и paired ratios](results/summary.json), [Windows matrix](results/windows-matrix-v1/result.json), [WSL matrix](results/wsl-matrix-v1/result.json).',
'- [Windows correctness](results/windows-correctness-v1/result.json), [WSL correctness](results/wsl-correctness-v1/result.json); рядом полные append-only native/IPC receipts.',
'- [Windows build-v2](results/windows-build-v2/build.json), [WSL build-v2](results/wsl-build-v2/build.json), исходники и сырые compiler logs.',
'- Первые v1 сборки обеих ОС не скомпилировались: rusqlite authorizer требует mutable connection. Исправление — эксклюзивный `&mut Store` на lifetime Session. [Windows ошибка](results/windows-build-v1/build.stderr.txt), [WSL ошибка](results/wsl-build-v1/build.stderr.txt) и исходные snapshots сохранены.',
'- [Побайтная архивация](results/archive.json), [журнал действий](../activity/actions.jsonl), [replay](REPLAY.md). Базы и binaries сохранены на E:/ext4 и не включены в Git.',
'- После timing исходные G2-базы повторно проверены SHA, текущий исполняемый код сверен со снимком компиляции: [Windows](results/windows-inputs.json), [WSL](results/wsl-inputs.json). Исходный Store остался побайтно прежним.',
'- После измерений replay driver получил явный `--correctness` и проверку совпадения binary; исходный измерявшийся harness сохранен по SHA. Offline audit подтверждает, что исторические прогоны действительно использовали прошедший correctness бинарник. Измерительные циклы не менялись.',
'', '## Вывод для концепции и следующего этапа',
'', 'Для уже закрепленного immutable root повторная проверка binding и чтение дешевы. Дорогую durable публикацию действительно можно амортизировать, сохраняя исходные flush-вызовы и защиту lifetime. Цена — более длительное удержание достижимого графа и необходимость явного scope/close; Session не дает бесплатного независимого первого запроса.',
'', 'Сохранить этот минимальный путь как кандидат для повторных чтений под одним владельцем. Следующий отдельный эксперимент для обычной сборки должен проверить bounded набор разных корней, реальный спрос/закрытие владельцев и память/pinning, либо перейти к независимым P03/P05 доказательствам по [ведомости M0](../M0-GATES.md). Масштаб evaluator нельзя вывести из повторного чтения одного root. **P04 standalone latency, P03/P05, G2 и M0 остаются открытыми.**', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n');print('Rendered REPORT.md from audited session receipts')
