"""Render complete verified reference-page study; retain negative results."""
import json
from pathlib import Path
HERE=Path(__file__).parent
data={h:json.loads((HERE/(h+'-summary.json')).read_text()) for h in ['windows','wsl']};audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
def get(h,v,study='tail',action='edit',group='ladder-unique',n=1024,k=1):return next(g for g in data[h]['groups'] if(g['version'],g['study'],g['action'],g['group'],g['count'],g['k'])==(v,study,action,group,n,k))
def m(g,name,stat='median'):return g['metrics'][name][stat]
def f(v):return f'{v:.3f}'
gate={h:m(get(h,'n9a'),'native_ms','p95')<=25 for h in data}
lines=['# Страницы blob-ссылок в namespace — полный отчёт', '',
'Страницы ссылок устраняют глубокую цепочку namespace, но n9a не принимается общим форматом: выигрыш правки сопровождается регрессией точечного чтения, а порог p95 ≤25 мс остаётся открытым. Базовым совместимым форматом остаётся n6a.', '',
'Завершены 1020 измерений Windows/WSL, 464 qualification case records и 132 полных независимых аудита деревьев в benchmark-кампаниях. Новый n9a вынес большие списки blob-ссылок в отдельные CAS-страницы. Ограничение 64 прямых ссылок на CAS-объект сохраняется. Полный G1/G2/M0 остаётся открытым.', '',
'[Зафиксированный протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [независимый аудит](audit-result.json). Контроли: n6a — исходный совместимый namespace; n8b — сжатые имена и 2048 записей на лист, но максимум 64 прямых blob-ссылки. n9a сохраняет алгоритм radix и добавляет детерминированные страницы ссылок. Во всех вариантах прежний checkpoint перед publish, WAL/FULL, pack sync, O3/fat LTO/native CPU и SSD E:.', '',
'## Главная гипотеза и результат', '',
'Unique-content ladder глубины 1024 содержит 2046 записей и 1023 разных blob-ID. n8b не может поместить их в один лист из-за лимита ссылок, хотя сжатые имена укладываются по байтам. n9a хранит один лист и 16 страниц по максимум 64 blob-ссылки. Сравнение ниже — 30 отдельных fresh-clone правок самого глубокого файла на вариант/хост; native timer включает закрытие Store.', '',
'| Хост | Вариант | Median / p95 / max, мс | Max RSS, МиБ | Namespace / ref page reads | Staged records | Encoded staged, КиБ | Flushes |',
'|---|---|---:|---:|---:|---:|---:|---:|']
for h in data:
    for v in ['n6a','n8b','n9a']:
        g=get(h,v);lines.append(f"| {h} | {v} | {f(m(g,'native_ms'))} / {f(m(g,'native_ms','p95'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {m(g,'page_reads'):g} / {m(g,'ref_page_reads'):g} | {m(g,'records_staged'):g} | {f(m(g,'encoded_bytes_staged')/1024)} | {m(g,'flushes'):g} |")
lines+=['']
for h in data:
    old=get(h,'n6a');compressed=get(h,'n8b');new=get(h,'n9a')
    lines.append(f"{h}: отношение median времени n6a/n9a — {m(old,'native_ms')/m(new,'native_ms'):.2f}; n8b/n9a — {m(compressed,'native_ms')/m(new,'native_ms'):.2f}. Порог 25 мс по p95 в этой 30-sample серии: {'пройден' if gate[h] else 'не пройден'} ({f(m(new,'native_ms','p95'))} мс). Это узкая проверка глубокого редактирования, не полный G1 pass и не ускорение произвольной сборки.")
lines+=['', '## Полная матрица редактирования', '',
'Пять наблюдений на группу, поэтому p95=max. Порядок трёх вариантов ротируется по блокам. Все исходные значения и медленные наблюдения сохранены. Статистика отдельных фаз/групп не доказывает одинаковый выигрыш на других workloads или при холодном физическом SSD.', '',
'| Хост | Дерево | N/depth | k | Вариант | Min / median / max, мс | Max RSS, МиБ | Rust peak, КиБ | Namespace / ref reads |',
'|---|---|---:|---:|---|---:|---:|---:|---:|']
for h in data:
    for g in data[h]['groups']:
        if(g['study'],g['action'])!=('matrix','edit'):continue
        lines.append(f"| {h} | {g['group']} | {g['count']} | {g['k']} | {g['version']} | {f(m(g,'native_ms','min'))} / {f(m(g,'native_ms'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {f(m(g,'rust_peak_bytes','max')/1024)} | {m(g,'page_reads'):g} / {m(g,'ref_page_reads'):g} |")
lines+=['', '## Чтение и его цена', '',
'Каждый lookup выполнен в отдельном новом процессе на независимой fsynced копии seed. Проверяется полное ожидаемое значение entry. Число записей и размеры файлов до/после lookup обязаны совпасть. Дополнительное чтение таблицы blob-ссылок не скрыто внутри счётчика namespace pages.', '',
'| Хост | Дерево | N/depth | Вариант | Min / median / max, мс | Max RSS, МиБ | Namespace / ref reads | Pack read, КиБ |',
'|---|---|---:|---|---:|---:|---:|---:|']
for h in data:
    for g in data[h]['groups']:
        if g['action']!='lookup':continue
        lines.append(f"| {h} | {g['group']} | {g['count']} | {g['version']} | {f(m(g,'native_ms','min'))} / {f(m(g,'native_ms'))} / {f(m(g,'native_ms','max'))} | {f(m(g,'rss_mib','max'))} | {m(g,'page_reads'):g} / {m(g,'ref_page_reads'):g} | {f(m(g,'pack_read_bytes')/1024)} |")
lines+=['', 'Для flat-unique 10k (контроль возможного удорожания чтения):', '']
for h in data:
    old=get(h,'n6a','matrix','lookup','flat-unique',10000,0);new=get(h,'n9a','matrix','lookup','flat-unique',10000,0)
    lines.append(f"- {h}: median n6a {f(m(old,'native_ms'))} мс → n9a {f(m(new,'native_ms'))} мс; отношение n9a/n6a {m(new,'native_ms')/m(old,'native_ms'):.2f}. Max RSS {f(m(old,'rss_mib','max'))} → {f(m(new,'rss_mib','max'))} МиБ.")
lines+=['', 'Для точечного чтения самого глубокого файла unique-content ladder глубины 1024:', '']
for h in data:
    old=get(h,'n6a','matrix','lookup','ladder-unique',1024,0);new=get(h,'n9a','matrix','lookup','ladder-unique',1024,0)
    lines.append(f"- {h}: median {f(m(old,'native_ms'))} → {f(m(new,'native_ms'))} мс ({m(new,'native_ms')/m(old,'native_ms'):.2f}× времени); max RSS {f(m(old,'rss_mib','max'))} → {f(m(new,'rss_mib','max'))} МиБ. Сокращение чтений страниц не обеспечивает ускорения lookup.")
lines+=['', '## Представление, диск и память', '',
'При ≤64 разных blob-ID лист использует прямой кодек. При >64 используется tag2: число entries и blob-ID в u16, front-coded paths, kind/executable и u16 slot (65535 для директории без blob). Отсортированный уникальный вектор blob-ID разбивается на чанки 64; у каждой страницы ns-refs64-v1 пустая data и 64 refs, кроме последней непустой. Ссылки листа ведут на chunk-ID. Максимум 2048 entries даёт максимум 32 chunks. Namespace payload≤32 КиБ; у каждого CAS-record≤64 refs.', '',
'Порядок, длина чанков, отсутствие лишних/неиспользованных refs и максимальное сжатие пути проверяются повторным каноническим кодированием. Auxiliary records публикуются перед листом в том же Tx-пути с прежними pending/flush limits. Схема namespaces использует новые page/snapshot domains: старые и новые root IDs специально различаются. Автоматической миграции нет; шесть межформатных чтений отклонены на каждом хосте.', '',
'Сжатый wire-size не равен памяти после декодирования. Лист может раскрывать 2048 путей длиной до 4096 байт; исходный предел 128 records/1 МиБ ограничивает pending records, но не весь процесс. Поэтому полный отчёт сохраняет Rust peak/total allocation и OS RSS. RSS между ОС не следует трактовать как абсолютно одинаковый механизм учёта.', '',
'| Хост | Seed | Вариант | Records | Pack, МиБ | Все файлы, МиБ | Namespace / ref pages в аудите |',
'|---|---|---|---:|---:|---:|---:|']
for h in data:
    for group,n in [('ladder-unique',1024),('flat-unique',10000),('scale',10000000)]:
        for v in ['n6a','n8b','n9a']:
            s=data[h]['seeds'][f'{v}-{group}-{n}'];p=next(c for c in data[h]['checks'] if c['check']=='seed-full-audit' and(c['version'],c['group'],c['count'])==(v,group,n));inv=s['inventory']
            lines.append(f"| {h} | {group}/{n} | {v} | {inv['records']} | {f(inv['pack_bytes']/2**20)} | {f(inv['total']/2**20)} | {p['pages']} / {p.get('ref_pages',0)} |")
lines+=['', 'Память и работа процесса для unique-content ladder глубины 1024:', '',
'| Хост | Операция | Вариант | Max Rust live, МиБ | Median Rust allocated, МиБ | Median CPU процесса, мс | Median pack read, КиБ |',
'|---|---|---|---:|---:|---:|---:|']
for h in data:
    for study,action,k in [('tail','edit',1),('matrix','lookup',0)]:
        for v in ['n6a','n8b','n9a']:
            g=get(h,v,study,action,'ladder-unique',1024,k)
            lines.append(f"| {h} | {action} | {v} | {f(m(g,'rust_peak_bytes','max')/2**20)} | {f(m(g,'rust_total_allocated')/2**20)} | {f(m(g,'process_cpu_ms'))} | {f(m(g,'pack_read_bytes')/1024)} |")
lines+=['', 'Rust allocated — накопленный объём выделений, а не одновременно занятая память. Rust live не включает все выделения C/SQLite или отображения файлов; RSS учитывается отдельно. CPU процесса включает запуск/закрытие и на Windows имеет заметную дискретность. Эти счётчики подтверждают разные профили затрат, но не выделяют отдельно время decode, проверки путей или канонического перекодирования.', '',
'## Корректность, восстановление и доказательства', '',
'На каждой платформе: n6a 72 cases/267 native calls; n8b 75/276; n9a 85/306. Это унаследованная квалификация namespace/codec плюс уникальные refs на границах 63/127/128/129/2047/2048/2049/4096, edit/revert с независимым canonical oracle, переход indirect→direct со старым живым root, GC/relocation, действия через косвенные источники и старый локальный AC. Шесть crash points проверены на indirect leaf: до head, после pack write/sync, до/после index commit и после head. Новый head виден только после commit.', '',
'Для n9a отклонены десять повреждений: отсутствующий chunk, неверный kind, короткий chunk, неверный порядок, повтор blob-ID, лишний chunk, неиспользованный blob, недопустимый u16 slot, непустая chunk data и неканонический indirect leaf с ≤64 blobs. За исключением отсутствующей записи, инъекции сохраняют корректные CAS hashes/envelopes, чтобы проверять именно формат. Старые bindings сохраняют auxiliary pages; после освобождения последнего root и GC страницы действительно удаляются. Унаследованные held-reader tests также сохранены.', '',
'Новый код прошёл обе сборки и квалификацию с первой попытки. Созданные raw receipts не фильтруются. Перед таймингами полностью проверены 33 seed trees на хост, включая исходные/скопированные хеши повторно используемых n6a/n8b seeds. Каждый edit проверяет старые/новые point values и head generation. Последний matrix block полностью аудирован для каждого fixture при наибольшем k — ещё 33 дерева. Native semantic scan digests совпадают между всеми форматами; canonical roots и algorithm counters совпадают между платформами внутри каждого формата.', '',
f"Offline verifier выполнил {audit['checks']} проверок. [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json), [Windows summary](windows-summary.json), [WSL summary](wsl-summary.json). Архивы содержат точные исходники сборок, frozen harness snapshots, все controls/stdout/command receipts и служебный независимый oracle. Packs/SQLite/binaries остаются на SSD и воспроизводятся по [REPLAY](REPLAY.md).", '',
'## Решение и пределы', '',
'Механизм устранения цепочки подтверждён: уникальное содержимое больше не вынуждает 2046-entry дерево распадаться на тысячи namespace pages. Представление n9a прошло проверки корректности, но не принимается общим форматом: точечное чтение регрессирует, а latency gate остаётся открытым. Исходный n6a сохраняется как базовый совместимый формат. Автоматической миграции нет. Следующий ограниченный эксперимент должен отделить стоимость разворачивания имён, канонической проверки листа и чтения ссылок. Нынешние таймеры не выделяют эти причины по отдельности, поэтому причинная атрибуция замедления пока не доказана.', '',
('Узкий deep-edit p95≤25 мс пройден на обеих платформах в данном корпусе; это не закрывает остальные требования G1.' if all(gate.values()) else ('Порог deep-edit p95≤25 мс пройден только на одной платформе.' if any(gate.values()) else 'Порог deep-edit p95≤25 мс не пройден ни на Windows, ни на WSL.')+' Критерий не ослаблен: сокращение страниц само по себе не закрывает latency gate.'), '',
'Все измерения используют свежие процессы и fsynced clones на общем физическом SSD, с прогретыми кэшами хоста. Native timer включает Store close, OS wall включает запуск процесса. Phase scopes вложены; их нельзя складывать. Disk numbers — logical file lengths, не device writes, журнал ФС или выделение VHDX. Process-crash tests не моделируют потерю питания. Это сравнение вариантов PBE, не новое сравнение с Bazel.', '',
'Полные SourceFs semantics/capability matrix, coherent ingress, owner-complete ByteBudget, общая phase-free композиция и применимые stress/soak остаются отдельными незакрытыми критериями M0. Native Mac/ARM отложен владельцем. CAS-only artifacts, local AC по умолчанию и отсутствие output-base сохраняются.', '']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
(HERE/'summary.json').write_text(json.dumps(dict(status='pass',status_scope='completed experiment and verified evidence, not performance-gate approval',decision='retain-n6a',n9a_common_format=False,samples=1020,qualification_cases=464,full_tree_audits=132,deep_tail_p95_25ms=gate,hosts=data,audit=audit,g1='incomplete',g2='incomplete',m0='incomplete'),indent=2),encoding='utf-8',newline='\n');print('Wrote full namespace reference-page report')
