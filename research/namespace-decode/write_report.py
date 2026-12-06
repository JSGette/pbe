import json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
data={h:json.loads((HERE/f'{h}-final-summary.json').read_text()) for h in ['windows','wsl']};pilot={h:json.loads((HERE/f'{h}-pilot-summary.json').read_text()) for h in data};audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
def get(h,v,action='edit',study='tail',group='ladder-unique',n=1024,k=None,source=None):
    k=(1 if action=='edit' else 0) if k is None else k
    return next(g for g in (data if source is None else source)[h]['groups'] if tuple(g[x] for x in ['version','action','study','group','count','k'])==(v,action,study,group,n,k))
def m(g,key,stat='median'):return g['metrics'][key][stat]
def f(v):return f'{v:.3f}'
gates={h:m(get(h,'n10a'),'native_ms','p95')<=25 for h in data}
adopt=all(m(get(h,'n10a',a),'native_ms')<m(get(h,'n9a',a),'native_ms') for h in data for a in ['edit','lookup'])
proof={}
for h in data:
    with zipfile.ZipFile(HERE/'evidence'/f'{h}.zip') as z:proof[h]=json.loads(z.read(f'namespace-decode-{h}-validator/complete.json'))
lines=['# Namespace: декодирование и проверка имён без аллокаций', '',
('Локальная оптимизация проверки имён принята для исследовательского n9a: n10a быстрее в глубоком чтении и правке на обеих ОС, сохраняя формат, CAS-ID и правила валидации.' if adopt else 'Оптимизация квалифицирована, но единого выигрыша глубоких операций на обеих ОС недостаточно для принятия; исходный вариант сохранён.'), '',
'Это результат отдельного эксперимента M0. Он не утверждает n9a/n10a общим форматом вместо n6a и не закрывает полные G1/G2/M0. Проверены 680 замеров (40 пилотных + 640 финальных), 510 новых qualification cases, ещё 170 повторно используемых cases неизменного n9a и 42 полных аудита деревьев (40 финальной кампании + 2 пилота).', '',
'[Протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [независимый аудит](audit-result.json), [предыдущий эксперимент](../namespace-refs/REPORT.md). Все сборки O3/fat LTO/native CPU; Windows и WSL на SSD E:. Native Mac/ARM отложен владельцем.', '',
'## Диагноз до изменения', '',
'n9p отличается от n9a только таймерами. Добавлены отдельные интервалы чтения ссылок, разворачивания entries, канонической проверки листа и проверки путей. На каждом хосте перед пилотом пройдены все 85 cases / 306 native calls. Пилот содержит пять чередующихся пар edit/lookup для каждого из двух вариантов.', '',
'| Хост | Lookup n9a / n9p, мс | Path validation, мс | Ref reads, мс | Entry reconstruction, мс | Canonical decode, мс | Path / native | Path / canonical |',
'|---|---:|---:|---:|---:|---:|---:|---:|']
for h in data:
    old=get(h,'n9a','lookup','matrix',source=pilot);p=get(h,'n9p','lookup','matrix',source=pilot);gate=pilot[h]['candidate_gate'];assert gate['proceed']
    lines.append(f"| {h} | {f(m(old,'native_ms'))} / {f(m(p,'native_ms'))} | {f(m(p,'phase_path_validation_ms'))} | {f(m(p,'phase_decode_refs_ms'))} | {f(m(p,'phase_decode_entries_ms'))} | {f(m(p,'phase_decode_canonical_ms'))} | {gate['path_over_native']:.1%} | {gate['path_over_canonical']:.1%} |")
lines+=['', 'Заранее установленное условие для кандидата выполнено на обеих ОС: path validation ≥50% canonical decode и ≥30% native lookup. Этот таймер учитывает все вызовы path_valid, включая проверку запрошенного ключа. Поэтому отношение к canonical decode — диагностическое сравнение, а не строгая доля внутри непересекающегося интервала.', '',
'Исходный name_valid создаёт uppercase String для каждого компонента пути, чтобы отвергать зарезервированные Windows-имена. n10a сохраняет проверку допустимых символов, длину, точки и reserved stems, но сравнивает ASCII с CON/PRN/AUX/NUL/COM1–9/LPT1–9 без создания строки. Только src/source_validation.rs изменён относительно n9a. n10p добавляет ровно те же таймеры, что n9p.', '',
'## Производительность без новых таймеров', '',
'30 чередующихся пар на операцию и хост; unique-content ladder глубины 1024, 2046 entries. Изменяется или читается самый глубокий файл. Значения ниже измерены на n9a/n10a, без нового профилирования.', '',
'| Хост | Операция | Вариант | Median / p95 / max, мс | Max RSS, МиБ | Max Rust live, МиБ | Median Rust allocated, МиБ |',
'|---|---|---|---:|---:|---:|---:|']
for h in data:
    for action in ['edit','lookup']:
        for v in ['n9a','n10a']:
            g=get(h,v,action);lines.append(f"| {h} | {action} | {v} | {f(m(g,'native_ms'))} / {f(m(g,'native_ms','p95'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {f(m(g,'rust_peak_bytes','max')/2**20)} | {f(m(g,'rust_total_allocated')/2**20)} |")
lines+=['']
for h in data:
    gain={a:m(get(h,'n9a',a),'native_ms')/m(get(h,'n10a',a),'native_ms') for a in ['edit','lookup']}
    lines.append(f"- {h}: ускорение median edit {gain['edit']:.2f}×, lookup {gain['lookup']:.2f}×. Deep-edit p95 {f(m(get(h,'n10a'),'native_ms','p95'))} мс: порог 25 мс {'пройден' if gates[h] else 'не пройден'}.")
lines+=['', '## Фазы и накладные расходы измерения', '',
'Все интервалы ниже относятся к matrix n=5. При декодировании decode_canonical вызывает leaf, а его цикл — path_valid. Но при правке leaf также строит новую страницу, а path_valid отдельно проверяет входные пути. Поэтому суммарные таймеры перекрываются и не образуют одну строгую иерархию; их нельзя складывать. Изменён способ проверки reserved names целиком: этот эксперимент не разделяет стоимость allocation, копирования и смены регистра внутри старой функции.', '',
'| Хост | Операция | Профиль | Native, мс | Path validation, мс | Decode refs, мс | Decode entries, мс | Decode canonical, мс |',
'|---|---|---|---:|---:|---:|---:|---:|']
for h in data:
    for action in ['edit','lookup']:
        for v in ['n9p','n10p']:
            g=get(h,v,action,'matrix');lines.append(f"| {h} | {action} | {v} | {f(m(g,'native_ms'))} | {f(m(g,'phase_path_validation_ms'))} | {f(m(g,'phase_decode_refs_ms'))} | {f(m(g,'phase_decode_entries_ms'))} | {f(m(g,'phase_decode_canonical_ms'))} |")
lines+=['', '| Хост | Операция | Пара | Median profile / unprofiled |', '|---|---|---|---:|']
for h in data:
    for a in ['edit','lookup']:
        for plain,profile in [('n9a','n9p'),('n10a','n10p')]:lines.append(f"| {h} | {a} | {profile}/{plain} | {m(get(h,profile,a,'matrix'),'native_ms')/m(get(h,plain,a,'matrix'),'native_ms'):.3f} |")
lines+=['', 'Отношение ниже 1 в короткой серии не означает отрицательную стоимость таймера: порядок, компоновка кода и шум влияют на наблюдения. Авторитетный эффект — сравнение двух непрофилированных вариантов в серии n=30.', '',
'## Полная финальная матрица', '',
'Пять ротируемых блоков; p95=max при n=5. Shared/unique ladder depth 1024, flat unique 10k, flat shared 1M с k=1/100/10000. Все варианты, операции и наблюдения сохранены; 10M performance здесь не проверяется заново.', '',
'| Хост | Дерево / N | Операция / k | Вариант | Min / median / max, мс | Max RSS, МиБ |', '|---|---|---|---|---:|---:|']
for h,v in data.items():
    for g in v['groups']:
        if g['study']=='matrix':lines.append(f"| {h} | {g['group']} / {g['count']} | {g['action']} / {g['k']} | {g['version']} | {f(m(g,'native_ms','min'))} / {f(m(g,'native_ms'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} |")
lines+=['', '## Семантика, память и воспроизводимость', '',
'Нативный differential probe компилирует точные функции из build-n9a и build-n10a. На каждой ОС: 951581 имя, 648378 принятых; все ответы одинаковы. Проверены все ASCII-строки длиной ≤2, фиксированный граничный алфавит до длины 4, reserved stems/extensions и регистр, длины около 128, Unicode/пунктуация и 200000 детерминированных случайных имён. Counting allocator: 626340 выделений старой функции, 0 новой. Это доказательство для указанного корпуса плюс локальная эквивалентность сравнения; не исчерпывающий перебор всех строк до 128 байт.', '',
'На каждой ОС заново выполнены 85 cases / 306 native calls для n9p, n10a и n10p. Неизменные n9a binary/source hashes и его прежние 85 cases включены как контроль. Сохранены malformed codec/reference pages, границы имён/путей, canonical edit/revert, GC/relocation, held readers, source actions/local AC и process-crash publication. Исходный формат и правила namespace не ослаблены. CAS-ID, значения, head generations и алгоритмические счётчики равны между всеми вариантами и хостами.', '',
'Перед измерением финальной матрицы полностью проверены 4 общих seed trees на хост. После таймингов — 16 итоговых деревьев, включая полный 1M после k=10000. Пилот добавляет ещё один аудит seed на хост. Старые и новые point values и head проверяются после каждой правки; lookup не меняет число записей и размеры файлов. Физические данные остаются на SSD.', '',
'Устранение маленьких краткоживущих выделений не гарантирует снижения пикового RSS: декодированные пути и прочие структуры остаются. Rust allocated — суммарные выделенные байты; Rust live и OS RSS имеют разный охват. Pending 128 records / 1 MiB не является полным ByteBudget процесса.', '',
f"Независимый verifier: {audit['checks']} проверок. [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json), [Windows final](windows-final-summary.json), [WSL final](wsl-final-summary.json), [Windows pilot](windows-pilot-summary.json), [WSL pilot](wsl-pilot-summary.json). Архивы сохраняют исходники, адаптированные runners, controls/stdout, старую квалификацию, компиляторы и хеши. Единственный неуспешный подготовительный read-командный поиск ожидал функцию в forest.rs; поиск уточнён до source_validation.rs, ошибка сохранена в общем журнале. Сборки, native qualification и замеры прошли с первой попытки.", '',
'## Решение и следующий шаг', '',
('Принять локальную проверку имён без промежуточной строки в исследовательском варианте n10a; общий выбор disk format остаётся прежним.' if adopt else 'Сохранить прежнюю проверку как baseline до разрешения наблюдаемых регрессий.'),
'Следующий ограниченный probe — сокращение повторной проверки общих префиксов глубоких путей с доказательством той же семантики. Текущая оптимизация сохраняет полный повторный обход компонентов; никаких проверок она не пропускает.', '',
'Native timer включает Store close, OS wall включает запуск; copy/fsync и аудиты вне native timer. Свежий процесс/clone не означает холодный физический SSD. Process-crash не равен power loss. Это сравнение вариантов PBE, а не новый benchmark против Bazel. CAS-only artifacts, local AC по умолчанию и отсутствие output-base сохранены. Полные SourceFs/ingress, ByteBudget, phase-free composition и остальные критерии M0 остаются открытыми.', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
summary=dict(status='pass',status_scope='completed experiment and verified evidence, not full M0 approval',decision='adopt-allocation-free-validator' if adopt else 'retain-validator',samples=680,new_qualification_cases=510,reused_qualification_cases=170,full_tree_audits=42,validator_cases_per_host=951581,deep_tail_p95_25ms=gates,hosts=data,pilot=pilot,audit=audit,m0='incomplete')
(HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in summary.items() if k not in ['hosts','pilot','audit']}))
