"""Complete broad comparison, with the frozen selection rule evaluated verbatim."""
import json
from pathlib import Path
HERE=Path(__file__).parent
hosts={h:json.loads((HERE/f'{h}-summary.json').read_text()) for h in ['windows','wsl']}
audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
def metric(g,key='native_ms',part='median'):return g['metrics'][key][part]
def pair(h,g):
 return next(x for x in hosts[h]['groups'] if x['version']=='n11a' and all(x[k]==g[k] for k in ['study','action','group','count','k']))
comparisons=[];tails=[];gates={}
for h,s in hosts.items():
 for old in s['groups']:
  if old['version']!='n6a':continue
  new=pair(h,old);c=dict(host=h,study=old['study'],action=old['action'],group=old['group'],count=old['count'],k=old['k'],old=old,new=new,latency_ratio=metric(new)/metric(old),rss_ratio=metric(new,'rss_mib','max')/metric(old,'rss_mib','max'))
  (tails if old['study']=='tail' else comparisons).append(c)
 matrix=[c for c in comparisons if c['host']==h];tail=[c for c in tails if c['host']==h];edit=next(c for c in tail if c['action']=='edit')
 gates[h]=dict(deep_medians_improve=all(c['latency_ratio']<1 for c in tail),all_matrix_latency_within_10percent=all(c['latency_ratio']<=1.1 for c in matrix),all_matrix_rss_within_25percent=all(c['rss_ratio']<=1.25 for c in matrix),deep_edit_p95_ms=metric(edit['new'],part='p95'),deep_edit_p95_under_25ms=metric(edit['new'],part='p95')<=25)
recommend=all(all(v[k] for k in ['deep_medians_improve','all_matrix_latency_within_10percent','all_matrix_rss_within_25percent','deep_edit_p95_under_25ms']) for v in gates.values())
decision='recommend-n11a-research-default' if recommend else 'retain-n6a-default-n11a-qualified-candidate'
regressions=[c for c in comparisons if c['latency_ratio']>1.1 or c['rss_ratio']>1.25]
summary=dict(status='pass',samples=800,new_qualification_cases=0,reused_qualification_cases=314,full_tree_audits=88,format_rejection_cases=4,decision=decision,gates=gates,comparisons=comparisons,tails=tails,regressions=regressions,audit=audit,m0='incomplete')
(HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
lines=['# Широкое сравнение namespace: n6a и n11a','',
'Полный отчёт по замороженному протоколу; parent d964175, RFC v0.33. Windows x86_64 и WSL Linux x86_64, SSD E: и E:-backed ext4. Native Mac/ARM отложены владельцем.','',
'## Решение','',('**Рекомендовать n11a общим исследовательским форматом.**' if recommend else '**Сохранить n6a базовым форматом, n11a — проверенным кандидатом.**')+' Полные G1/G2/M0 остаются открытыми. Правило выбора зафиксировано до измерений и не добавляет новых требований к исходному RFC.','',
'[Протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [все агрегаты](summary.json), [независимый аудит](audit-result.json), [журнал действий](../activity/actions.jsonl).','',
'Кандидат оценивается целиком: front coding, страницы до 2048 записей, отдельные ограниченные страницы blob-ссылок, проверка имён без uppercase String и повторное использование проверки целых общих компонентов пути. n6a использует страницы до 128 записей. Этот эксперимент не приписывает весь эффект одному из изменений.','',
'Нативный код и бинарники не менялись и не пересобирались. Отличаются пять файлов: forest.rs, namespace.rs, namespace_api.rs, namespace_batch.rs и source_validation.rs. Остальные исходники, включая хранилище, checkpoint policy, таймеры и параметры сборки, совпадают. Два формата намеренно имеют разные CAS-домены и ID.','',
'## Правило выбора','',
'Для рекомендации n11a общим исследовательским форматом нужны: все проверки корректности; ускорение медиан глубокой правки и чтения на обеих ОС; каждая медиана основной матрицы <=1,10 от n6a; каждый максимум RSS <=1,25 от n6a; p95 глубокой правки <=25 мс на обеих ОС. Средний выигрыш не скрывает отдельный провал.','',
'| ОС | Глубокие медианы лучше | Все медианы <=1,10 | Все RSS <=1,25 | p95 правки, мс | p95 <=25 |','|---|---|---|---|---:|---|']
for h,g in gates.items():lines.append(f"| {h} | {g['deep_medians_improve']} | {g['all_matrix_latency_within_10percent']} | {g['all_matrix_rss_within_25percent']} | {g['deep_edit_p95_ms']:.3f} | {g['deep_edit_p95_under_25ms']} |")
lines+=['','## Глубокая лестница с уникальным содержимым','',
'Глубина 1024, 2046 записей. 30 наблюдений на вариант и операцию; порядок чередуется. p95 — nearest rank, все выбросы сохранены.','',
'| ОС | Операция | n6a median / p95, мс | n11a median / p95, мс | Ускорение медианы | n6a / n11a max RSS, MiB |','|---|---|---:|---:|---:|---:|']
for c in tails:
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['action']} | {metric(a):.3f} / {metric(a,part='p95'):.3f} | {metric(b):.3f} / {metric(b,part='p95'):.3f} | {1/c['latency_ratio']:.2f}x | {metric(a,'rss_mib','max'):.3f} / {metric(b,'rss_mib','max'):.3f} |")
lines+=['','## Нарушения консервативного правила выбора','',
'Показаны все группы с отношением медиан >1,10 или максимумов RSS >1,25. Это пороги данного эксперимента, а не доказанная статистическая граница; в матрице пять наблюдений на вариант.','',
'| ОС | Набор / count | Операция / k | n6a -> n11a median, мс | Отношение времени | Отношение RSS |','|---|---|---|---:|---:|---:|']
for c in regressions:lines.append(f"| {c['host']} | {c['group']} / {c['count']} | {c['action']} / {c['k']} | {metric(c['old']):.3f} -> {metric(c['new']):.3f} | {c['latency_ratio']:.3f} | {c['rss_ratio']:.3f} |")
if not regressions:lines.append('| — | Нарушений в матрице нет | — | — | — | — |')
lines+=['','## Полная матрица времени','',
'Все 56 пар групп (112 агрегатов вариантов), по пять наблюдений на вариант. Здесь p95 равен максимуму. Исходные массивы, CPU, время запуска процесса, фазы, чтение пакетов, аллокации и структурные счётчики доступны в JSON и архивах.','',
'| ОС | Набор / count | Операция / k | n6a median / p95, мс | n11a median / p95, мс | n11a/n6a |','|---|---|---|---:|---:|---:|']
for c in comparisons:
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['group']} / {c['count']} | {c['action']} / {c['k']} | {metric(a):.3f} / {metric(a,part='p95'):.3f} | {metric(b):.3f} / {metric(b,part='p95'):.3f} | {c['latency_ratio']:.3f} |")
lines+=['','## Полная матрица памяти','',
'RSS — максимум наблюдений процесса. Rust peak — медиана пика запрошенной Rust-памяти; не включает память нативной БД и overhead аллокатора. Эти показатели не взаимозаменяемы.','',
'| ОС | Набор / count | Операция / k | n6a / n11a max RSS, MiB | n6a / n11a median Rust peak, MiB | n6a / n11a cumulative allocations, MiB |','|---|---|---|---:|---:|---:|']
for c in comparisons:
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['group']} / {c['count']} | {c['action']} / {c['k']} | {metric(a,'rss_mib','max'):.3f} / {metric(b,'rss_mib','max'):.3f} | {metric(a,'rust_peak_bytes')/2**20:.3f} / {metric(b,'rust_peak_bytes')/2**20:.3f} | {metric(a,'rust_total_allocated')/2**20:.3f} / {metric(b,'rust_total_allocated')/2**20:.3f} |")

lines+=['','## Исходные деревья и размер хранилища','',
'Логическая сумма размеров файлов после полного seed; это не физические записи SSD и не размер выделения VHDX. Количество страниц и записей проверено независимым обходом.','',
'| ОС | Набор / count | n6a / n11a файлы, MiB | n6a / n11a namespace pages | n11a ref pages |','|---|---|---:|---:|---:|']
for h,s in hosts.items():
 for old in [x for x in s['checks'] if x['check']=='seed-full-audit' and x['version']=='n6a']:
  new=next(x for x in s['checks'] if x['check']=='seed-full-audit' and x['version']=='n11a' and x['group']==old['group'] and x['count']==old['count'])
  key=f"{old['group']}-{old['count']}";a=s['seeds']['n6a-'+key];b=s['seeds']['n11a-'+key]
  lines.append(f"| {h} | {old['group']} / {old['count']} | {a['inventory']['total']/2**20:.3f} / {b['inventory']['total']/2**20:.3f} | {old['pages']} / {new['pages']} | {new.get('ref_pages',0)} |")
lines+=['','## Стоимость точечного чтения','',
'Полный набор lookup-групп. Pack bytes — измеренные чтения из пакетов за операцию, не физические device reads. Большая страница может уменьшить число переходов и одновременно увеличить объём декодирования. Ref page reads учитываются отдельно; уменьшение файлов на диске само по себе не доказывает ускорение чтения.','',
'| ОС | Набор / count | n6a / n11a pack read bytes | n6a / n11a page reads | n11a ref reads |','|---|---|---:|---:|---:|']
for c in comparisons:
 if c['action']!='lookup':continue
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['group']} / {c['count']} | {metric(a,'pack_read_bytes'):.0f} / {metric(b,'pack_read_bytes'):.0f} | {metric(a,'page_reads'):.0f} / {metric(b,'page_reads'):.0f} | {metric(b,'ref_page_reads'):.0f} |")
lines+=['','## Диагностика максимальных задержек','',
'Максимальная глубокая правка каждого варианта выбрана после измерений только для объяснения мест задержки. Основной p95 рассчитан по всем 30 наблюдениям. Фазы вложены и не складываются; их расположение не устанавливает физическую причину I/O или влияние сторонних процессов.','',
'| ОС | Вариант / block | Native ms | Namespace work ms | Index commit ms | Pack sync ms | Store close ms |','|---|---|---:|---:|---:|---:|---:|']
for h,s in hosts.items():
 for v in ['n6a','n11a']:
  worst=max((r for r in s['tail_samples'] if r['version']==v and r['action']=='edit'),key=lambda r:r['native_ns']);t=worst['phase_trace']
  lines.append(f"| {h} | {v} / {worst['block']} | {worst['native_ns']/1e6:.3f} | {t['namespace_work']['ns']/1e6:.3f} | {t['index_commit']['ns']/1e6:.3f} | {t['pack_sync']['ns']/1e6:.3f} | {t['store_close']['ns']/1e6:.3f} |")
lines+=['','## Корректность, повторяемость и полнота','',
'- 800 новых измерений: 560 в основной матрице и 240 в 30-парных хвостах. Windows и WSL исполнялись последовательно.',
'- 88 полных проверок деревьев: по 22 исходных и 22 итоговых на ОС; сюда входят реальные наборы на 10 млн записей. Независимый Python-обход сверяет каждую запись; native full scan подтверждает семантический digest.',
'- 314 ранее завершённых qualification records использованы повторно: n6a 72 cases / 267 native calls и n11a 85 / 306 на каждой ОС. В них проверены head fencing, сохранение старых снимков, GC/relocation, действия и локальный AC, квоты и process-fault recovery. Они не выдаются за новые тесты.',
'- Идентичность бинарника, каждого исходника, build manifest и qualification проверена до замеров и повторно при сборе доказательств. O3, fat LTO, codegen-units=1, panic=abort, incremental=false, target-cpu=native; native C flags: /O2 /Ob3 /arch:AVX2 на Windows, -O3 -march=native -mtune=native на Linux.',
'- Корни и структурные счётчики стабильны внутри версии и совпадают между ОС. Между форматами совпадают полные значения и семантические digests; разные CAS-ID ожидаемы.',
'- Каждая правка проверяет новые значения, старый снимок и generation-2 head; каждый lookup оставляет инвентарь файлов и CAS-записей неизменным. Pending records остаются в пределах 1 MiB.',
'- Четыре новых проверки несовместимости: оба направления чтения чужого snapshot на каждой ОС отклонены с invalid namespace snapshot. Тихой миграции нет.',
f"- Независимый архивный аудит: {audit['checks']} проверок. Проверены хеши, flags/binary provenance, receipts каждого процесса, связи samples/rows/stdout, каждый агрегат и семантические проверки.",
'','| ОС | Архив, bytes | SHA-256 |','|---|---:|---|']
for h in hosts:
 m=json.loads((HERE/'evidence'/f'{h}-manifest.json').read_text());lines.append(f"| {h} | {m['archive_bytes']} | {m['archive_sha256']} |")
lines+=['','[Windows manifest](evidence/windows-manifest.json), [Windows evidence](evidence/windows.zip), [WSL manifest](evidence/wsl-manifest.json), [WSL evidence](evidence/wsl.zip). В архивах сохранены исходники, build/qualification receipts, frozen harnesses, команды и результаты. Физические CAS/SQLite и исполняемые файлы остаются на SSD; сборка воспроизводится по исходникам и флагам.','',
'## Ограничения и следующий шаг','',
'Это warm-host namespace microbenchmarks. Копирование и fsync клона, семантические проверки и полные аудиты находятся вне native timer; закрытие Store входит в него, запуск процесса измеряется отдельно. Нового сравнения полного build с Bazel здесь нет. Пять наблюдений не дают точной оценки хвостов; p95 по 30 наблюдениям — эмпирический порядок, не гарантия эксплуатации.','',
'В [предыдущем независимом эксперименте](../namespace-prefix/REPORT.md) тот же n11a на Windows имел p95 глубокой правки 45,982 мс. Текущий протокол и другой контрольный вариант дают новое наблюдение, но не отменяют тот провал и не доказывают стабильный эксплуатационный SLA. Порог 25 мс сохранён; все исходные выбросы обоих экспериментов доступны.','',
'Общий CAS и локальный AC включены; output base отсутствует. Проверка record/pending limits не заменяет owner-complete ByteBudget. Полные parent/traversal/BUILD/overlay semantics, source ingress/provenance, capability matrix, G2-G4 и native Mac/ARM остаются открытыми. Power loss, физический cold и длительная production stability этим прогоном не доказаны.','']
latency_fail=[c for c in regressions if c['latency_ratio']>1.1]
if latency_fail:
 worst=max(latency_fail,key=lambda c:c['latency_ratio'])
 next_step=f"Профилировать {worst['action']} в {worst['group']}/{worst['count']} (k={worst['k']}): отдельно измерить чтение пакетов, подготовку ссылок, восстановление записей и каноническую проверку; затем проверить узкий кандидат на том же контрпримере и отрицательных контролях."
elif any(not g['all_matrix_rss_within_25percent'] for g in gates.values()):
 next_step='Исследовать рост RSS и владение декодированными страницами на провалившихся группах до изменения общего формата.'
elif any(not g['deep_edit_p95_under_25ms'] for g in gates.values()):
 next_step='Отдельно исследовать хвосты durable publication/Store close, сохранив FULL, atomic heads и порог 25 мс.'
else:
 next_step='Зафиксировать рекомендацию формата и перейти к оставшимся SourceFs/ingress/capability требованиям G1; эта рекомендация не закрывает их.'
summary['next_step']=next_step
(HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
lines.append(next_step);lines.append('')
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
print(json.dumps(dict(decision=decision,gates=gates,regressions=[{k:c[k] for k in ['host','action','group','count','k','latency_ratio','rss_ratio']} for c in regressions],next_step=next_step)))
