import json
from pathlib import Path
HERE=Path(__file__).parent
data={h:json.loads((HERE/(h+'-summary.json')).read_text()) for h in ['windows','wsl']}
audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
(HERE/'summary.json').write_text(json.dumps(dict(status='pass',hosts=data,audit=audit,m0='incomplete'),indent=2),encoding='utf-8',newline='\n')
lines=['# Форматы CAS namespace и хвосты задержек: полный отчёт', '',
'Завершён ограниченный эксперимент Windows/WSL: **480 замеров,348 итоговых qualification case records,126 полных аудитов деревьев**. Все финальные проверки корректности прошли. Сжатие путей и крупные листья помогают деревьям с общими данными, но не закрывают общий случай глубокой иерархии с уникальными файлами. **G1/M0 остаются открытыми**; порог25мс не изменён.', '',
'Исходная точка — [n4/n5](../namespace-opt/REPORT.md), коммит `76484ea28179c77ec7d366fef4a94bb80af18c5c977255e2eb0fc24e6dca7eb3`. Полный протокол: [PROTOCOL](PROTOCOL.md); воспроизведение: [REPLAY](REPLAY.md); [журнал действий](../activity/actions.jsonl). Все большие CAS/сборки размещены на E: NTFS и ext4 WSL в VHDX на E:. Хосты используют одну машину и измерены последовательно.', '',
'## Что реализовано', '',
'| Вариант | Изменение | Совместимость |', '|---|---|---|',
'| n5 | Предыдущий совместимый baseline без новых таймеров | radix-v1 |',
'| n6a | n5 + 12 групп таймеров + генератор directory/file ladder | Те же CAS-ID, что n5 |',
'| n7a | Front coding полных путей в листьях; упаковка символов абсолютного префикса ветви в4 бита; до128 entries | Новый домен radix-fc-v1/128, ns-page-fc128 |',
'| n8b | Тот же codec, лист до2048 entries | Новый домен radix-fc-v1/2048, ns-page-fc2048 |', '',
'Сохраняются32КиБ payload/64 прямые ссылки,128 records/1МиБ pending,квота4ГиБ,SQLite WAL/FULL и фактический cache8МиБ. Идентификаторы новых форматов сравниваются внутри формата; между форматами проверяется одинаковый семантический поток. Миграция старого формата не реализована: неподходящая версия snapshot явно отвергается. CAS и локальный AC остаются включёнными по умолчанию, output base не добавлен.', '',
'Rust1.94.0: opt-level3, fat LTO, codegen-units1, panic abort, incremental off, target-cpu=native. C/C++: Windows /O2 /Ob3 /arch:AVX2; WSL -O3 -march=native -mtune=native. Точные исходники, Cargo.lock, версии, окружение и SHA бинарников находятся в архивах.', '',
'## Метод и границы измерения', '',
'На каждом хосте180 layout samples: три варианта × пять блоков ×12 сценариев. Flat10k/1M/10M сk1/100; directory depth1/16/128/1024; directory/file ladder depth1024 с4 общими или1023 уникальными blobs. Порядок вариантов циклически меняется. Ещё60 samples:30 попарных n5/n6a изменений10M/k100, порядок чередуется.', '',
'Каждый edit начинается со свежей fsync-копии проверенного seed. Копирование, хеширование, lookup/head проверки и полные аудиты вне native timer. Проверены старые и новые значения, generation2, повторяемые canonical roots. Полностью прочитаны27 seeds и36 final-block деревьев/хост; независимая Python-модель проверяет записи, canonical codec, CAS hashes, counts/order и blobs, native scan подтверждает одинаковые semantic digests. Фоновых сборок/других кампаний во время замеров нет; медленные samples не удалялись.', '',
'В таблицах median/p95 — миллисекунды native edit; p95 пяти samples равен максимуму, это не надёжная оценка редких хвостов. Для30 samples используется nearest-rank p95. RSS — OS peak процесса к ACK; Rust peak — только учтённые Rust allocations. Pending1МиБ не является полной ByteBudget. Логические file lengths/encoded bytes не доказывают физическую запись SSD/VHDX и не включают журнал ФС. Это namespace microbenchmarks, не end-to-end ускорение Bazel; предыдущий [Bazel comparison](../bazel-comparison/REPORT.md) остаётся отдельным экспериментом.', '',
'## Все результаты layout', '']
for host,s in data.items():
    lines += [f'### {host}', '', '| Сценарий / entries или depth / k | Вариант | median мс | p95=max мс | RSS max МиБ | Rust peak max КиБ | reads | staged | encoded КиБ |', '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for g in sorted((g for g in s['groups'] if g['study']=='layout'),key=lambda g:(g['group'],g['count'],g['k'],g['version'])):
        m=g['metrics'];lines.append(f"| {g['group']}/{g['count']}/{g['k']} | {g['version']} | {m['native_ms']['median']:.3f} | {m['native_ms']['p95']:.3f} | {m['rss_mib']['max']:.3f} | {m['rust_peak_bytes']['max']/1024:.1f} | {m['page_reads']['median']:.0f} | {m['records_staged']['median']:.0f} | {m['encoded_bytes_staged']['median']/1024:.1f} |")
    lines.append('')
lines += ['## Фазы глубоких изменений', '', 'Медианы (мс) отдельных величин; они не обязательно принадлежат одному sample и не складываются из-за вложенных интервалов.', '', '| Хост/сценарий | Вариант | CPU | work | publish | pack sync | checkpoint | index commit | close |', '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for host,s in data.items():
    for g in s['groups']:
        if g['study']!='layout' or g['count']!=1024:continue
        m=g['metrics'];keys=['process_cpu_ms']+['phase_'+p+'_ms' for p in ['namespace_work','namespace_publish','pack_sync','cas_checkpoint','index_commit','store_close']]
        lines.append('| '+host+'/'+g['group']+' | '+g['version']+' | '+' | '.join(f"{m[k]['median']:.3f}" for k in keys)+' |')
lines += ['', '## Размер исходных CAS', '', 'Показаны данные Windows; canonical roots и semantic digests также совпали на WSL. SQLite/file lengths могут различаться между платформами; оба набора сохранены в summary.', '', '| Дерево | Вариант | records | pack МиБ | все файлы МиБ |', '|---|---|---:|---:|---:|']
for key,s in data['windows']['seeds'].items():
    i=s['inventory'];lines.append(f"| {key.split('-',1)[1]} | {key.split('-',1)[0]} | {i['records']} | {i['pack_bytes']/(1<<20):.3f} | {i['total']/(1<<20):.3f} |")
lines += ['', '## Задержки и цена измерения', '',
'Ранее Windows n5/10M/k100 дал941.832мс при78.125мс CPU и2.219мс open; обычные samples107.556–209.581мс имели те же algorithm/IO counters и allocations. Это свидетельство ожидания вне CPU, но не доказательство конкретной причины (SSD, scheduler, antivirus). У исходного sample не было фазовых таймеров; задним числом приписывать его fsync нельзя.', '',
'Новая серия ниже — самостоятельная репликация. n5/n6a используют один seed и требуют абсолютно одинаковые результаты edit и counters. Таймеры меняют исполнение; разница малых серий не является точной причинной оценкой их цены.', '',
'| Хост | Вариант | n | median мс | p95 мс | max мс | CPU median мс | RSS max МиБ |', '|---|---|---:|---:|---:|---:|---:|---:|']
for host,s in data.items():
    for g in (g for g in s['groups'] if g['study']=='tail'):
        m=g['metrics'];lines.append(f"| {host} | {g['version']} | 30 | {m['native_ms']['median']:.3f} | {m['native_ms']['p95']:.3f} | {m['native_ms']['max']:.3f} | {m['process_cpu_ms']['median']:.3f} | {m['rss_mib']['max']:.3f} |")
lines += ['', 'Фазы пяти самых медленных **инструментированных** samples на каждом хосте (мс):', '', '| Хост/block | native | CPU | work | publish | pack sync | checkpoint | index commit | store close |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for host,s in data.items():
    for r in sorted((r for r in s['tail_samples'] if r['version']=='n6a'),key=lambda r:r['native_ns'],reverse=True)[:5]:
        t=r['phase_trace'];vals=[r['native_ns']/1e6,r['cpu_ns']/1e6]+[t[k]['ns']/1e6 for k in ['namespace_work','namespace_publish','pack_sync','cas_checkpoint','index_commit','store_close']]
        lines.append('| '+host+'/'+str(r['block'])+' | '+' | '.join(f'{v:.3f}' for v in vals)+' |')
lines += ['', 'Фазы вложены: work включает промежуточные flush, publish включает финальную запись/commit, index_apply включает commit, put_total включает prepare/lookup и последующие фазы. Их нельзя складывать. Полные ns/count/max_ns всех12 групп доступны в raw rows/summary. Эти интервалы локализуют наблюдаемое ожидание, но не определяют физическую причину на уровне устройства или ОС.', '',
'## Корректность, ошибки и решение', '',
'Финальные n6a:56 cases/187 calls; n7a/n8b:59/196 каждый, на каждом хосте. Покрыты randomized/mixed edits, delete/revert/canonical roots, ABA/case/type/path rejection, границы127/128/129/2047/2048/2049 и64/65refs,4096-byte path/reject4097, seek/ordinal, quota,8/16 readers, GC/relocation, crash до/после publication, action/local-AC adapter, повреждение данных и три valid-hash неканонических codec payload. Размеры crash/quota fixtures увеличены до1M/10M, чтобы сжатие не обходило проверяемую границу; адаптации сохранены.', '',
'Сохранённые неудачные попытки:', '',
'- n6: ошибка компиляции instrumentation (положение inner attribute и qualification Instant); исправлено вn6a.',
'- Первый long-path fixture нарушал существующий предел128байт/component. Исправлен только fixture; native корректно отказал.',
'- n7: namespace checks прошли, action seal обнаружил старый discriminator snapshot; исправлено вn7a/n8a.',
'- n8a Windows: Cargo взял n7a executable из общего target из-за сохранённых copy2 mtimes. Qualification остановился на независимом snapshot oracle. SHA обоих бинарников одинаков; n8a/n8b source hashes одинаковы, корректно пересобранный n8b имеет иной SHA. build.py теперь обновляет mtimes копии перед Cargo. Невалидный бинарник не участвовал в performance samples.', '',
'- Квитанция подготовки n8b ошибочно содержала leaf_cap128; реальные исходники, codec и независимые проверки используют2048. Исходная квитанция сохранена с [явным исправлением](PROVENANCE-CORRECTION.json); генератор исправлен для replay. Бинарник и source hashes не изменялись.', '',
'Сжатие сохраняется как полезный измеренный приём, но новый формат не принимается как production baseline. При64 уникальных refs namespace вновь ветвится. Вn8b нижняя граница7байт/entry допускает gather всего2046-entry ladder, затем64-ref cap вынуждает rebuild разветвлённого дерева:3837 page reads/3839 staged records вместо2031/2033 уn6a. Для shared4 ladder достаточно1read/3records. Это ограничение представления и collapse-эвристики, а не проблема hash throughput. Нужен следующий отдельный эксперимент: ref indirection/разделение namespace и blob refs либо bounded directory/B-tree; обязательны уникальные blobs, depth1024, per-edit memory и прежний25мс порог.', '',
'n5 остаётся совместимой экспериментальной исходной точкой. Переход на изменённые CAS-ID не оправдан одними shared-content результатами. Полный SourceFs/parent/BUILD/overlay контракт, coherent live ingress, owner-complete ByteBudget, G2/G4–G6, решение G3 и S14/native Mac/ARM остаются в [M0 ledger](../M0-GATES.md). Production soak этим конечным процессным стендом не доказан.', '',
'## Проверка и публикационные материалы', '', f"Offline verifier: **{audit['checks']} проверок**, status=pass; canonical roots совпали между хостами, semantic digests — между форматами. [Результат аудита](audit-result.json).", '',
'[Windows summary](windows-summary.json), [WSL summary](wsl-summary.json), [Windows evidence](evidence/windows.zip), [WSL evidence](evidence/wsl.zip), [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json). Архивы включают точные source/build/harness/control/native receipts и неудачные кандидаты; физические packs/SQLite/исполняемые файлы остаются на SSD и воспроизводятся поREPLAY.', '']
focus=['## Ключевые результаты', '']
for host,s in data.items():
    def group(v,g):return next(r['metrics'] for r in s['groups'] if r['study']=='layout' and r['version']==v and r['group']==g and r['count']==1024)
    d0,d1=group('n6a','depth'),group('n8b','depth');u0,u1=group('n6a','ladder-unique'),group('n8b','ladder-unique')
    focus.append(f"- **{host}**: depth1024 median {d0['native_ms']['median']:.3f}→{d1['native_ms']['median']:.3f}мс, RSS max {d0['rss_mib']['max']:.3f}→{d1['rss_mib']['max']:.3f}МиБ. Unique ladder median {u0['native_ms']['median']:.3f}→{u1['native_ms']['median']:.3f}мс, RSS {u0['rss_mib']['max']:.3f}→{u1['rss_mib']['max']:.3f}МиБ. Сравнение n6a→n8b; все5 samples/группу сохранены.")
    wide={v:next(r['metrics'] for r in s['groups'] if r['study']=='layout' and r['version']==v and r['group']=='scale' and r['count']==10000000 and r['k']==100) for v in ['n6a','n8b']};w0,w1=wide['n6a'],wide['n8b'];size=[s['seeds'][v+'-scale-10000000']['inventory']['total']/(1<<20) for v in ['n6a','n8b']]
    focus.append(f"- **{host},10M/k100**: median {w0['native_ms']['median']:.3f}→{w1['native_ms']['median']:.3f}мс; исходный CAS {size[0]:.3f}→{size[1]:.3f}МиБ. Однако encoded bytes staged {w0['encoded_bytes_staged']['median']:.0f}→{w1['encoded_bytes_staged']['median']:.0f}: более крупные листья увеличивают объём перекодирования. Это не физическая write amplification устройства.")
    worst=max((r for r in s['tail_samples'] if r['version']=='n6a'),key=lambda r:r['native_ns']);t=worst['phase_trace']
    focus.append(f"- **{host}, хвосты**: худший инструментированный sample {worst['native_ns']/1e6:.3f}мс, CPU {worst['cpu_ns']/1e6:.3f}мс; суммарные интервалы index_commit {t['index_commit']['ns']/1e6:.3f}мс, checkpoint {t['cas_checkpoint']['ns']/1e6:.3f}мс, pack_sync {t['pack_sync']['ns']/1e6:.3f}мс, close {t['store_close']['ns']/1e6:.3f}мс. Это локализация конкретного нового sample, не объяснение исходного941.832мс выброса.")
focus += ['', 'Дополнительно проверены12 направленных отказов чтения несовместимых snapshot (6/хост). Первый Windows probe ошибочно искал текст ошибки вstderr, тогда как native правильно вернул structured JSON error вstdout; исправлен только проверяющий harness, исходная попытка сохранена.', '']
focus += ['`quota_checkpoint` выполняет `PRAGMA wal_checkpoint(TRUNCATE)` перед каждым CAS publish. В10M/k100 четыре публикации вызывают четыре checkpoint и четыре commit. Измеренные длительности указывают на повторное сохранение SQLite как отдельное направление оптимизации: проверить ограниченный по квоте WAL и менее частый checkpoint, сохранив FULL durability, atomic head, recovery и admission. Такой вариант здесь не реализован и не объявлен проверенным.', '']
lines[4:4]=focus
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n');print(json.dumps(dict(report=str(HERE/'REPORT.md'),lines=len(lines))))
