import json
from pathlib import Path

HERE = Path(__file__).parent
s = json.loads((HERE / 'summary.json').read_text())
lines = ['# P03: устранение обязательного пробела чтения; приоритет закрытия M0', '',
         f'Решение по зафиксированному протоколу: **{s["decision"]}**.', '',
         'Работа начата после решения владельца остановить дополнительную оптимизацию namespace.',
         'Проверяется конкретный провал Windows: полное чтение должно достигать100k/s.',
         'n12a сохранён локальным кандидатом, n6a остаётся общей форматной базой.', '',
         '[Протокол диагностики](PROTOCOL.md), [протокол кандидата](CANDIDATE.md),',
         '[машинная сводка и аудит](summary.json), [воспроизведение](REPLAY.md),',
         '[порядок закрытия M0](../m0-closure/PLAN.md), [решения по объёму](../m0-closure/DECISIONS.md).', '',
         '## Результаты', '',
         'Actual100M inventory,256MiB профиль, три чередующихся блока; медианы.',
         'Полные uniform reads проверяют payload и SHA256. Это warmed OS-cache профиль;',
         'каждый warmup и его холодные промахи сохранены отдельно. Порог не переносится на cold-device I/O.', '',
         '| Хост / backend | v9 reads/s | pg1 reads/s | Изменение | pg1 min reads/s | mixed nodes/s | max RSS MiB | lifecycle s |',
         '|---|---:|---:|---:|---:|---:|---:|---:|']
for host,h in s['hosts'].items():
    for backend in ['sqlite','rocks']:
        old = h['groups']['v9'][backend]
        new = h['groups']['pg1'][backend]
        a = old['full_reads']['uniform']['median_per_second']
        b = new['full_reads']['uniform']['median_per_second']
        lines.append(f'| {host} / {backend} | {a:.0f} | {b:.0f} | {100*(b/a-1):+.1f}% | {new["full_reads"]["uniform"]["min_per_second"]:.0f} | {new["mixed_node_commits_s"]:.0f} | {new["peak_rss_mib"]:.2f} | {new["lifecycle_median_seconds"]:.3f} |')
lines += ['', 'Lifecycle включает ingest/update, полный read oracle, cursor, delete, relocation, GC/compact',
          'и чтение выживших записей, с открытием/закрытием процессов. Mixed nodes/s — число узлов',
          'в атомарных1024-node batches, не число транзакций и не одиночных sync-записей.', '',
          'WSL lifecycle имеет большой разброс: pg1 SQLite2.53/4.20/2.54s,',
          'pg1 Rocks11.68/12.18/2.64s; исходный Rocks7.86/11.71/2.69s.',
          'Причина этих write/maintenance задержек не установлена. Код записи не менялся;',
          'нельзя приписывать их read-оптимизации или заявлять универсальное превосходство backend.',
          'Все наблюдения сохранены; заявляется только результат зафиксированного профиля.', '',
          '| Хост | ≥100k full reads/s | ≥20k mixed nodes/s | ≤256MiB RSS | SQLite ≤1.2× Rocks lifecycle | Correctness |',
          '|---|---|---|---|---|---|']
for host,h in s['hosts'].items():
    lines.append('| '+host+' | '+' | '.join('PASS' if h['gates'][k] else 'FAIL' for k in ['full_uniform_reads','mixed_node_commits','process_memory','lifecycle_vs_rocks','correctness'])+' |')
lines += ['', 'Минимальные pg1 mixed node commits/s: '+ '; '.join(f'{host}/{backend}: {min(h["groups"]["pg1"][backend]["mixed_node_commits_s_samples"]):.0f}' for host,h in s['hosts'].items() for backend in ['sqlite','rocks'])+'.']
lines += ['', 'Полная сводка содержит каждую выборку, минимум, sequential/Zipf и исходный v9.',
          'SQLite — выбранный reference; RocksDB остаётся измеряемой альтернативой,',
          'включая его отрицательные результаты. Исторический tuned Bloom control не смешан с default Rocks этой серии.', '',
          '## Причина и изменение', '',
          'v9 выполнял metadata-запрос размера pack перед каждым чтением. pg1 проверяет переполнение',
          'offset+length, выполняет точное positional read до получения всех байтов и проверяет SHA256.',
          'Короткое чтение/ошибка не возвращают запись. Для пустого значения metadata-проверка сохранена:',
          'нулевой read-loop не доказывает допустимость offset. Размер не кешируется — append другого',
          'publisher после открытия Store должен оставаться видимым.', '',
          'Не изменены locator48bytes,8-byte keys, предел1MiB, generation, FULL/sync,',
          'pack-before-index, shared reader/GC lock или код записи. Текст диагностической ошибки EOF уточнён.', '',
          '| Хост / backend | index ns/read | metadata ns/read | pack read ns/read | SHA256 ns/read |',
          '|---|---:|---:|---:|---:|']
for host,h in s['hosts'].items():
    for backend,values in h['diagnostic_ns_per_record'].items():
        lines.append('| '+host+' / '+backend+' | '+' | '.join(f'{values[k]:.1f}' for k in ['index','metadata','pack_read','checksum'])+' |')
lines += ['', 'Это диагностические таймеры pg0; итоговые скорости измерены отдельными v9/pg1 без таймеров.', '',
          '## Проверки и сохранённые неудачные попытки', '',
          'На каждом хосте:48 диагностических observations;96 дополнительных проверок pack/locator;',
          '18 сценариев atomic/recovery/corruption;20 сценариев pin lifetime/GC/submitters;',
          '96 full-read observations (48 measured и48 warmup) и120 lifecycle операций.',
          f'Независимый аудит архивов, команд, источников и сводки: **{s["checks"]} проверок**.', '',
          '24 boundary cases выполнены двумя backend и двумя proof wrappers. Они включают пустой',
          'record на EOF и за EOF, усечение, overflow, oversized locator, повреждённый digest,',
          'старую/отсутствующую generation, append и truncate после открытия. Положительные значения',
          'сверены по независимым длине/SHA256. storage.rs wrapper совпадает байт-в-байт с соответствующим бинарником.', '',
          'Сохранены неуспешная Windows сборка pgq0 (форматирование digest), первая qualification',
          '(append-only тестовый дескриптор не позволял truncate) и запуск correctness без обязательного --name.',
          'Исправлены только тестовые обёртки/вызовы; pg1 не менялся. Финальные wrappers — pgq0b/pgq1a.',
          'Также сохранены служебные поиски, включая ошибку несуществующего summarize.py.', '',
          'Архивы [Windows](evidence/windows.zip) и [WSL](evidence/wsl.zip),',
          'их [Windows manifest](evidence/windows-manifest.json) и [WSL manifest](evidence/wsl-manifest.json)',
          'содержат raw receipts, исходники, флаги, хеши и все warmups. Крупные stores и бинарники остаются на SSD.', '',
          '## Что это закрывает в M0', '',
          'Результат относится к измеренному P03 adapter и явно заданному профилю. Он не квалифицирует',
          'shared256-bit CAS/AC schema, owner-complete ByteBudget, полный G2 или G0. Write amplification',
          'не переизмерялась этим read-only изменением; прежние receipts сохраняют прежний scope.',
          'Нет нового сравнения полных сборок с Bazel. Native Mac/ARM отложены владельцем.', '',
          'Следующая обязательная работа — согласовать ownership/admission и cancel/GC в минимальной',
          'общей CAS/AC/evaluator композиции. Дополнительная namespace-оптимизация снята с пути закрытия.',
          'G3 имеет явное мотивированное DEFER обобщённого cross-context/remote metadata reuse;',
          'локальный AC по умолчанию и exact reuse сохранены. G1/G4/G5/G6 и финальный G0 review остаются открытыми.']
(HERE / 'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
print(s['decision'])
