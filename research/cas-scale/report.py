"""Render only audited results; numerical misses remain explicit."""
import json,statistics
from pathlib import Path
here=Path(__file__).parent;s=json.loads((here/'summary.json').read_text());assert s['status']=='pass'
lines=['# CAS256: фактические100M записей и миллионные графы', '',
'Обязательный мост b4 → sc2 завершён на Windows и WSL. Решение: **'+s['decision']+'**. '
'Это доказательство масштаба конечной CAS/AC/evaluator композиции. Полные G2/G0/M0 остаются открытыми.', '',
'[Зафиксированный протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [машинный аудит](summary.json), '
'[Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json). '
'Действия и неудачные попытки сохранены в [журнале](../activity/actions.jsonl).', '',
'## Результат по отдельным критериям', '',
'| Критерий | Windows | WSL |', '|---|---:|---:|']
hs=[s['hosts'][h] for h in ['windows','wsl']]
def row(label,values):lines.append('| '+label+' | '+' | '.join(str(v) for v in values)+' |')
row('Реальный CAS inventory', ['1M → 10M → 100M']*2)
row('Максимальный рост RSS при неизменном demand; порог≤10%', [f"{(max(g['ratio'] for g in h['growth'])-1)*100:.3f}% — {'PASS' if h['pass_growth'] else 'FAIL'}" for h in hs])
row('Пиковый RSS sparse miss/exact, MiB',[f"{max(v['max_rss_bytes'] for v in h['latency'])/2**20:.2f}" for h in hs])
row('Пиковый RSS миллионных графов, MiB',[f"{max(g['rss'] for g in h['large']['graphs'])/2**20:.2f}" for h in hs])
row('Миллионные chain/fanout/shared fanin при64 subscribers',['PASS, точные root/value/count']*2)
row('GC: сохранить1M, удалить1M; снять корень и удалить1M',['PASS']*2)
row('Новые fault/streaming группы + c3 регрессии',['17 + 34 PASS']*2)
row('100M full reads/s, минимум из3 блоков',[f"{h['full_read_100m_min_per_second']:.0f}" for h in hs])
row('Справочный порог100k/s для100M full reads',['PASS' if h['full_read_reference']['pass_all_100m_blocks'] else '**FAIL**' for h in hs])
lines += ['', 'Порог скорости не снижен. Прохождение корректности и RSS не означает прохождение '
'P03 throughput. Прежний pg1 результат на8-byte keys не переносится на новую CAS256 схему. '
'Здесь payload8B, canonical record34B, CAS-ID32B; это отдельный профиль, а не парное сравнение с pg1 или Bazel.', '',
'## Что реализовано и переиспользовано', '',
'sc2 создаётся из неизменяемого b4. `budget.rs`, `accounting.rs`, `async_workers.rs`, '
'`evaluator.rs`, `storage.rs` и `reference/store.rs` совпадают побайтно; аудит проверяет это '
'между b4/sc2 и одинаковые исходники обеих ОС. Поэтому прежние10k CAS I/O/cancel schedules, '
'admission/oversize и1000 whole-request cancellation upper bounds сохраняют силу в своём '
'[ограниченном b4 объёме](../budget/REPORT.md). Они не объявляются новыми sc2 измерениями.', '',
'Изменены только необходимые пути масштаба: seed/reap evaluator разбиты на1024 записи; '
'GC использует ограниченные транзакции mark и проход sweep с продвигающимся ключом. '
'GC по-прежнему держит writer/exclusive lifetime; при reader pin откладывается. После '
'аварии повторяется mark от bindings, включая revoked owners. Добавлены bounded fixture '
'writer, full-read oracle и генератор канонической цепочки. Основной scheduler не заменён.', '',
'RAM512MiB: SQLite hard heap128MiB, page-cache target64MiB (в b4 было8MiB), общие '
'предварительно зарезервированные окна b4. Это coarse admission конечного пути, '
'а не универсальный per-object allocator. Независимые Rust requested bytes, native SQLite '
'и OS peak RSS проверены для каждого успешного native вызова. OS file cache и память '
'отдельного Python-оракула не входят в RSS native процесса.', '',
'Дисковая Q256GiB даёт64GiB metadata envelope и16GiB main-index arena. Это '
'логический лимит, а не предварительное выделение диска. Фактический catalog+packs '
'измерен ниже; перед каждым ростом проверен запас1.25× прогнозируемого роста +5GiB '
'(для первого1M использована консервативная оценка200B/record). Данные и сборки на '
'SSD E:, WSL ext4 также физически на E:. Артефакты только в CAS, local AC включён, '
'output base не добавлен.', '',
'## Реальный inventory и sparse demand', '',
'100M SHA256 identities сгенерированы через100 ограниченных sorted runs по1M. '
'4GB merged corpus имеет SHA256 `740fdd6085a4cc90f6583d5c39a4e8fb796a5843e9cf97a4e846f08f9fb9f001`; '
'ещё4GB занимают сохранённые runs. WSL читает тот же корпус через /mnt/e, но создаёт '
'собственную БД на ext4. Writer проверяет каждый canonical ID, порядок и range; '
'frontier атомарен с pack-before-index commit. Это controlled append-only fixture '
'cursor, не live inventory после произвольного GC. Inventory отдельно подтверждён '
'SQL COUNT и quick_check.', '',
'Первые1M/10M — префиксы глобально отсортированного набора, с ограниченным key range; '
'100M покрывает весь корпус. Это проверка роста inventory при фиксированном demand, '
'не benchmark случайной вставки. SQL counts включают дополнительные7 записей '
'контекстов/результатов со второй стадии; после миллионных графов —100000016.', '',
'| ОС | Inventory | Фактические файлы, GiB | Добавлено записей | Seed, с |', '|---|---:|---:|---:|---:|']
for host,h in s['hosts'].items():
    for st in h['stages']:lines.append(f"| {host} | {st['inventory']} | {st['actual_file_bytes']/2**30:.4f} | {st['seed']['seeded']} | {st['seed']['seed_ns']/1e9:.3f} |")
lines += ['', 'Seed включает чтение внешнего corpus; его время не является сравнением скорости '
'устройств или произвольного workload. Windows campaign и large полностью завершены '
'до начала WSL campaign; аудит проверяет эту границу. Все сборки O3/fat LTO/one codegen/native CPU. '
'Сведения о Rust/C-компиляторах и флагах, hash бинарников и исходников находятся в архивах.', '',
'Для каждой ОС:72 sparse measurements +12 warmups,9 full-read measurements +9 warmups. '
'Sparse arms: demand1k/10k ×1/64 requesters ×forced miss/exact ×3 inventory ×3 блока. '
'Forced miss снимает только binding; вычисление действительно выполняет все требуемые '
'узлы. Exact authorizer разрешает только cas_records/cas_bindings; source отсутствует, '
'evaluator не запускается. Приведены все восемь независимых RSS arms:', '',
'| ОС | Demand | Requesters | Путь | Max RSS1M, MiB | Max RSS100M, MiB | Рост |', '|---|---:|---:|---|---:|---:|---:|']
for host,h in s['hosts'].items():
    for g in h['growth']:lines.append(f"| {host} | {g['count']} | {g['requests']} | {g['action']} | {g['peaks']['1000000']/2**20:.3f} | {g['peaks']['100000000']/2**20:.3f} | {(g['ratio']-1)*100:.3f}% |")
lines += ['', 'Полные median latency каждого arm/inventory находятся в `summary.json:hosts.*.latency`. '
'Это три наблюдения на arm, без утверждения статистической значимости малых различий.', '',
'## Полные чтения, включая отрицательный результат', '',
'Каждый блок читает100000 uniform выбранных записей с повторениями. Проверяются '
'locator bounds/checksum, type, canonical SHA256, payload и отсутствие refs. '
'Python независимо проверяет все1.8M опубликованных query identities, ID sums и '
'trace hashes. Native читает3.4MB canonical payload за блок. `read_ns` исключает '
'preload query vector и открытие Store; полное native время/RSS сохранены отдельно. '
'Перед измерением выполнен такой же warmup. Это warmed профиль, не OS/device cold proof.', '',
'| ОС | Inventory | Все3 измерения, records/s | Max RSS, MiB |', '|---|---:|---|---:|']
for host,h in s['hosts'].items():
    for n in [1000000,10000000,100000000]:
        rs=[r for r in h['reads'] if r['inventory']==n];lines.append(f"| {host} | {n} | "+', '.join(f"{r['reads_per_second']:.0f}" for r in rs)+f" | {max(r['max_rss_bytes'] for r in rs)/2**20:.2f} |")
lines += ['', 'Все результаты, включая ниже100k/s, сохранены. Этот пакет не выбирает новый '
'backend: нет парного полного CAS256 lifecycle сравнения с RocksDB. SQLite сохраняется '
'reference; Windows throughput остаётся конкретным открытым критерием. Он не даёт '
'оснований ни для blanket G2 PASS, ни для бесконечного необязательного tuning.', '',
'## Миллионные графы и GC', '',
'Все графы выполняются на том же actual100M CAS с64 subscribers, без worker-specific '
'клонирования producers. Python проверяет итоговые значения и CAS roots. Chain '
'выполняет1000000 узлов, fanout1000001, shared fanin1000002; все64 roots завершены. '
'Следующий exact запрос подтверждает сохранённый результат без evaluator.', '',
'| ОС | Форма | Native время, с | Peak RSS, MiB |', '|---|---|---:|---:|']
for host,h in s['hosts'].items():
    for g in h['large']['graphs']:lines.append(f"| {host} | {g['shape']} | {g['native_ns']/1e9:.3f} | {g['rss']/2**20:.2f} |")
lines += ['', 'Отдельный GC store содержит1M unrelated records +1M связанных canonical records '
'и999999 ordered edges. Mark сохраняет всю цепь, sweep удаляет1M unrelated. '
'Полный Python catalog audit проверяет каждый record/edge/binding; затем выполнены '
'relocation и physical GC. Снятие корня удаляет оставшийся1M, records/edges становятся '
'нулевыми. Это million closure/sweep proof; задержка GC при100M не измерена.', '',
'| ОС | Keep1M/remove1M, с | RSS, MiB | После unbind remove1M, с | RSS, MiB |', '|---|---:|---:|---:|---:|']
for host,h in s['hosts'].items():
    g=h['large']['gc'];lines.append(f"| {host} | {g['keep_native_ns']/1e9:.3f} | {g['keep_rss']/2**20:.2f} | {g['release_native_ns']/1e9:.3f} | {g['release_rss']/2**20:.2f} |")
lines += ['', '## Доказательства, ошибки и оставшаяся граница', '',
'На каждой ОС17 новых групп: полностью независимый corpus oracle на1000100 IDs; '
'пять pack/index/frontier crash boundaries с recovery; частичный seed/reap с чистым '
'retry; пять форм графов; четыре reset/mark/sweep/finish GC faults. Дополнительно '
'повторены34 группы прежней composition на новом бинарнике. Сохранены corruption, '
'reader lifetime, revoke, source closure, exact bypass и atomic publication проверки.', '',
'sc1 не собрался на Windows из-за unsupported `u64: FromSql` в SQL count decoder. '
'Ошибка, исходники и лог сохранены; sc2 использует i64. Это единственная '
'предварительная native-сборка этого пакета и не часть итоговых timings.', '',
f"Архивный replay выполнил **{s['checks']} проверок** и сохранил отдельные функциональный, "
'RSS и throughput статусы. Source manifests связывают прежние b4 доказательства с '
'неизменёнными файлами, не перенося автоматически100M квалификацию8-byte adapter.', '',
'Закрыт ограниченный обязательный P05 мост: actual CAS256 inventory growth и '
'streamable million demand/closure на Windows/WSL. Остаются полная композиционная '
'квалификация G2 и Windows100M full-read threshold; cold/device/power-loss scope '
'не доказан. Следующий приоритет владельца — G1/G4 coherence/causal execution, '
'затем G5/G6 решения и применимый stress/G0 review. G3 generalized reuse имеет '
'мотивированный DEFER. Namespace tuning заморожен. Native Mac/ARM отложены '
'владельцем, а не пройдены. Этот конечный stress не является24-часовым soak.', '']
(here/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n');print('rendered audited CAS256 report')
