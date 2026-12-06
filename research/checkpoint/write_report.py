"""Render complete quantitative report from verified immutable receipts."""
import json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
data={h:json.loads((HERE/(h+'-summary.json')).read_text()) for h in ['windows','wsl']}
audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
def get(h,v,study='tail',group='scale',n=10000000,k=100):return next(g for g in data[h]['groups'] if (g['version'],g['study'],g['group'],g['count'],g['k'])==(v,study,group,n,k))
def m(g,name,stat='median'):return g['metrics'][name][stat]
def f(v):return f'{v:.3f}'
lines=['# Ограниченный WAL и частота checkpoint — полный отчёт', '',
'Завершены 530 измерений Windows/WSL, 336 qualification case records и 28 полных независимых аудитов деревьев. Все варианты используют совместимый исходный namespace-формат n6a. CAS-ID, содержимое, head generations и алгоритмические счётчики совпали между вариантами и платформами. Полный M0/G1/G2 остаётся открытым.', '',
'Сравнены cp0 (checkpoint перед каждым publish), cp1 (checkpoint только при нехватке безопасного запаса WAL) и cp2 (тот же запас плюс порог 8 МиБ). cp0 сохраняет старую политику с общей новой телеметрией и runtime-проверками. Отдельные n6a/cp0 пары измеряют цену этих проверок. [Протокол](PROTOCOL.md) зафиксирован до замеров; [повторение](REPLAY.md), [аудит](audit-result.json).', '',
'## Результат основной серии', '',
'Дерево 10 млн записей, 100 правок, 30 fresh-clone наблюдений на вариант/хост. Значения времени включают закрытие Store; p95 — nearest rank. RSS — максимум процесса, а не только Rust allocations.', '',
'| Хост | Вариант | Median, мс | p95, мс | Max, мс | Max RSS, МиБ | Checkpoint / publish | Max WAL, МиБ |',
'|---|---|---:|---:|---:|---:|---:|---:|']
for h in data:
    for v in ['cp0','cp1','cp2']:
        g=get(h,v);lines.append(f"| {h} | {v} | {f(m(g,'native_ms'))} | {f(m(g,'native_ms','p95'))} | {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {m(g,'checkpoint_actual'):g} / {m(g,'checkpoint_calls'):g} | {f(m(g,'checkpoint_wal_peak','max')/2**20)} |")
lines+=['']
for h in data:
    ref=get(h,'cp0');one=get(h,'cp1');two=get(h,'cp2');lines.append(f"{h}: отношение времени cp0/cp1 равно {m(ref,'native_ms')/m(one,'native_ms'):.2f} по median и {m(ref,'native_ms','p95')/m(one,'native_ms','p95'):.2f} по p95; cp0/cp2 — {m(ref,'native_ms')/m(two,'native_ms'):.2f} по median. Значение ниже1 означает замедление варианта. Коэффициенты относятся к данной операции, не к произвольной сборке или новому сравнению с Bazel.")
lines+=['', '## Полная матрица времени и памяти', '',
'По пять наблюдений в группе: здесь p95 равен max. Порядок трёх вариантов ротируется по блокам. Все медленные наблюдения сохранены. Между блоками есть заметная вариативность; median пяти layout samples может отличаться от median отдельной 30-sample tail серии. Сокращение числа checkpoint доказано счётчиками, но его нельзя превращать в универсальную оценку ускорения. Причина каждой задержки ОС/устройства отдельно не установлена. Данные — логические файлы на SSD E:, Windows NTFS и WSL ext4 в VHDX на том же SSD. Хосты запускались последовательно; device-cold результат не заявляется.', '',
'| Хост | Нагрузка | N | k | Вариант | Min / median / max, мс | Max RSS, МиБ | Max WAL, МиБ | Checkpoint / publish |',
'|---|---|---:|---:|---|---:|---:|---:|---:|']
for h in data:
    for g in data[h]['groups']:
        if g['study']!='layout':continue
        lines.append(f"| {h} | {g['group']} | {g['count']} | {g['k']} | {g['version']} | {f(m(g,'native_ms','min'))} / {f(m(g,'native_ms'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {f(m(g,'checkpoint_wal_peak','max')/2**20)} | {m(g,'checkpoint_actual'):g} / {m(g,'checkpoint_calls'):g} |")
lines+=['', '## Цена инструмента и разбор медленных операций', '',
'n6a/cp0: пять пар с чередующимся порядком, одинаковые roots/counters. Разность ниже включает runtime VFS/PRAGMA checks и high-water telemetry; малая выборка не изолирует их от шума ОС. Не сравнивать абсолютные времена с прежними кампаниями как причинный эффект.', '',
'| Хост | n6a median, мс | cp0 median, мс | Отношение cp0/n6a | Max RSS n6a / cp0, МиБ |',
'|---|---:|---:|---:|---:|']
for h in data:
    a=get(h,'n6a','instrumentation');b=get(h,'cp0','instrumentation');lines.append(f"| {h} | {f(m(a,'native_ms'))} | {f(m(b,'native_ms'))} | {m(b,'native_ms')/m(a,'native_ms'):.3f} | {f(m(a,'rss_mib','max'))} / {f(m(b,'rss_mib','max'))} |")
lines+=['', 'Для каждого варианта ниже показан худший sample из 30, с его собственными фазами. Интервалы вложены: namespace_work включает промежуточные flush, put_total — дочерние фазы, index_apply — commit. Их нельзя складывать. Native timer включает close; OS wall также включает запуск процесса.', '',
'| Хост | Вариант / блок | Native, мс | CPU, мс | Фазы, мс |', '|---|---|---:|---:|---|']
for h in data:
    for v in ['cp0','cp1','cp2']:
        s=max((s for s in data[h]['tail_samples'] if s['version']==v),key=lambda s:s['native_ns']);ph=s['phase_trace'];parts=', '.join(f"{name}={value['ns']/1e6:.3f}" for name,value in ph.items() if name in ['cas_checkpoint','index_commit','pack_sync','store_close','namespace_work'])
        lines.append(f"| {h} | {v} / {s['block']} | {f(s['native_ns']/1e6)} | {f(s['cpu_ns']/1e6)} | {parts} |")
lines+=['', 'Медианы отдельных фаз для tail и bulk ниже. После последнего соединения остаётся стоимость закрытия SQLite; отложенные checkpoint не делают её нулевой. Медианы разных фаз нельзя складывать в median полного вызова.', '',
'| Хост | Серия | Вариант | Checkpoint, мс | Index commit, мс | Store close, мс |', '|---|---|---|---:|---:|---:|']
for h in data:
    for study,k in [('tail',100),('layout',10000)]:
        for v in ['cp0','cp1','cp2']:
            g=get(h,v,study,k=k);lines.append(f"| {h} | {'bulk' if k==10000 else 'tail'} | {v} | {f(m(g,'phase_cas_checkpoint_ms'))} | {f(m(g,'phase_index_commit_ms'))} | {f(m(g,'phase_store_close_ms'))} |")
lines+=['', 'В WSL bulk сокращение времени промежуточных checkpoint сопровождается ростом времени index commit и Store close. Это наблюдение по измеренным фазам; отдельная причина задержек устройства/ОС здесь не установлена. Снижение количества checkpoint само по себе не доказывает снижение суммарной стоимости.', '', '## Квота, корректность и восстановление', '',
'Для общей квоты Q выделены M=Q/4 под metadata, D=M/4 под основную БД и W=M/2 под WAL. Перед publish рассчитывается T=32+(D/4096)×4120+1 МиБ: запас на WAL-заголовок, по одному frame для каждой страницы максимально допустимой БД и консервативный запас выравнивания. cp1 разрешает пропустить checkpoint только при текущая_длина_WAL+T≤W; иначе TRUNCATE обязан завершиться до append в pack. cp2 дополнительно вызывает его при длине WAL≥8 МиБ. Порог — точка запуска, не верхняя граница WAL.', '',
'Основная БД≤D, SHM≤M/8, прочие metadata≤M/8. Проверяется также верхняя оценка SHM для W. Суммарно D+W+M/8+M/8=M. Исходный pack/maintenance reserve сохраняется; max_page_count сам по себе WAL не ограничивает. Наблюдаемые пики сняты в точках inventory до/после publish, не непрерывным перехватом VFS. Это logical-file budget, не квота физического тома.', '',
'Граница доказательства: закреплённая SQLite, один координированный writer, фиксированные SQL-транзакции без savepoint/DDL/VACUUM, page_size4096, cache_spill OFF, auto-checkpoint OFF, synchronous FULL, локальный штатный unix/win32 VFS и runtime sector_size512..65536. В стенде SQLite 3.54.1, сектор 4096. Внешние SQL writers, произвольные VFS и иная схема транзакций требуют новой квалификации. [SQLite WAL](https://www.sqlite.org/wal.html) описывает запись изменённой страницы один раз в современной WAL-транзакции и влияние readers; [cache_spill](https://www.sqlite.org/pragma.html#pragma_cache_spill) — запрет промежуточного spill; [WAL/SHM format](https://www.sqlite.org/walformat.html) — frames и размеры shared-memory regions. Runtime file pointers и VFS проверяются через [sqlite3_file_control](https://www.sqlite.org/c3ref/c_fcntl_begin_atomic_write.html).', '',
'56 qualification cases на каждый вариант/хост: 42 унаследованных namespace case records; четыре runtime/quota checks (32/64/256 МиБ и 4 ГиБ); две принудительные checkpoint-crash точки; pinned SQL-reader rejection/release/retry; idle connection с двумя реальными checkpoint; пять active-WAL crash points; расчёт для 4065 квот 32..4096 МиБ. Process-crash проверки не моделируют потерю питания устройства. Долговечность FULL и pack sync сохранены.', '',
'| Хост | Вариант | Cases / native calls | Успехов до pinned отказа | Idle edits / checkpoint | Max idle WAL, МиБ |',
'|---|---|---:|---:|---:|---:|']
for h in data:
    with zipfile.ZipFile(HERE/'evidence'/f'{h}.zip') as z:
        for v in ['cp0','cp1','cp2']:
            pref=f'checkpoint-{h}-{v}-qualification/';pin=json.loads(z.read(pref+'pinned-events.json'));idle=json.loads(z.read(pref+'idle-events.json'));q=data[h]['qualification'][v]
            lines.append(f"| {h} | {v} | {q['cases']} / {q['calls']} | {len(pin)-1} | {len(idle)} / {sum(e['metrics']['actual'] for e in idle)} | {f(max(e['metrics']['wal_peak'] for e in idle)/2**20)} |")
lines+=['',
'Pinned reader видит прежнее SQL-состояние; когда запас исчерпан, checkpoint busy отклоняет запись без роста pack. После release операции и recovery проходят. Проверены сбои после pack write/sync, до/после index commit, перед/после forced checkpoint и на deferred path. Старые snapshots читаются, новый head появляется только после атомарного commit, integrity_check проходит.', '',
'## Полнота доказательств и ограничения', '',
f"Независимый offline verifier выполнил {audit['checks']} проверок. Архивы [Windows](evidence/windows-manifest.json) и [WSL](evidence/wsl-manifest.json) включают точные source/build receipts, frozen harness snapshots, все controls, stdout и native command records. [Windows summary](windows-summary.json) и [WSL summary](wsl-summary.json) содержат все значения, включая OS wall/CPU, Rust peak/total allocation, pack reads, record growth, encoded bytes, все phase intervals и WAL/metadata high-water marks.", '',
'Все 265 sample на хост начинают с fresh fsynced clone. Все пять n6a seed проверены по исходным и скопированным хешам и полным независимым обходом. Каждый edit проверяет старые/новые point values и head. В финальном блоке полностью проверены 10M/k10000, depth 1024 и unique-content ladder 1024 для всех трёх вариантов — ещё девять деревьев на хост. Pack/index/binary файлы остаются на SSD; воспроизведение создаёт их из опубликованных исходников.', '',
'Сохранены две ошибки запуска WSL cp1 build: сначала отсутствовал rustc в PATH, затем create-only каталог остановил повторную попытку. Незавершённый каталог переименован с проверкой границ; после настройки Rust окружения сборка и квалификация успешны. Ошибок native qualification или утраченных timing outliers нет. Ошибка чтения несуществовавшего M0-STATUS.md также сохранена в общем журнале; актуальный ledger — M0-GATES.md.', '',
'Изменение не устраняет дорогую deep-tree перестройку и зависимость namespace leaf packing от количества уникальных blob refs. Порог 25 мс не меняется. SourceFs completeness, coherent live ingress, owner-complete ByteBudget, полный phase-free interpreter, применимые stress/soak и native Mac/ARM ещё требуют работы. Сравнение с Bazel остаётся отдельной прежней кампанией; здесь обе стороны — варианты PBE.', '',
'## Решение', '',
'Решение retain: сохранить cp0/reference cadence в общем baseline. cp1 и cp2 прошли узкую квалификацию корректности, но не приняты как общий default. cp1 полезен как экспериментальный вариант для Windows bulk: он обменивает больший, явно ограниченный WAL на меньшее число checkpoint. В WSL cp1 ухудшил median и p95 tail, а также median большого пакета. cp2 улучшил Windows tail p95, но не дал одинакового преимущества на двух платформах. Пять layout observations и 30 tail observations не доказывают стабильное превосходство во всех условиях. Любая дальнейшая интеграция должна сохранять runtime assumptions, reject-before-pack, FULL, атомарные heads и recovery и повторить квалификацию целевой композиции. Эти измерения не назначают production default и не закрывают M0.', '',
'Следующий шаг к G1 — представление каталога, в котором упаковка страниц не ломается на unique-content deep tree; сравнить его с совместимым baseline и повторить 25 мс gate. Для G2 отдельно остаются owner-complete ByteBudget, полная композиция и применимый durability/stress scope. CAS-only artifacts, local AC по умолчанию и отсутствие output-base сохраняются.', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n');print('Wrote',HERE/'REPORT.md')
(HERE/'summary.json').write_text(json.dumps(dict(status='pass',samples=530,qualification_cases=336,full_tree_audits=28,hosts=data,audit=audit,m0='incomplete'),indent=2),encoding='utf-8',newline='\n')
