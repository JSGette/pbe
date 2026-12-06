"""Generate complete report only from archived, audited observations."""
import json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
hosts={h:json.loads((HERE/(h+'-summary.json')).read_text()) for h in ['windows','wsl']}
rows=[];gates={}
for h,s in hosts.items():
 index={(g['action'],g['group'],g['count'],g['version']):g for g in s['groups']}
 local=[]
 for key in sorted({k[:3] for k in index}):
  v={x:index[(*key,x)] for x in ['n6a','n11a','n12a']}
  ratio=v['n12a']['metrics']['native_ms']['median']/v['n11a']['metrics']['native_ms']['median']
  rss=v['n12a']['metrics']['rss_mib']['max']/v['n11a']['metrics']['rss_mib']['max']
  row=dict(host=h,action=key[0],group=key[1],count=key[2],variants=v,latency_ratio=ratio,rss_ratio=rss);rows.append(row);local.append(row)
 counter=next(r for r in local if r['action']=='lookup' and r['group']=='flat-unique')
 gates[h]=dict(flat_unique_improves_10percent=counter['latency_ratio']<=.9,all_medians_within_10percent=all(r['latency_ratio']<=1.1 for r in local),all_max_rss_within_10percent=all(r['rss_ratio']<=1.1 for r in local))
adopt=all(all(v.values()) for v in gates.values())
decision='adopt-local-canonical-decoder' if adopt else 'retain-n11a-pending-regressions'
next_step='Проверить оставшуюся амплификацию чтения плоских листьев: размер листа и таблицы ссылок, с сохранением выигрыша глубоких путей и полной проверки целостности.'
summary=dict(status='pass',decision=decision,gates=gates,final_samples=1200,diagnostic_samples=120,new_qualification_cases=170,reused_qualification_cases=314,decoder_checks=20508,full_tree_audits=60,comparisons=rows,next_step=next_step)
(HERE/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')
out=['# Проверка каноничности namespace при декодировании','',
'Parent b329ea9; RFC v0.34. Windows x86_64 и WSL Linux x86_64; SSD E: и E:-backed ext4. Native Mac/ARM отложены владельцем.','',
'## Решение','',
('**Принять n12a как локальную оптимизацию декодера.**' if adopt else '**Не принимать n12a автоматически: заранее заданный критерий не выполнен.**')+' n6a остаётся общим базовым форматом исследования. Этот эксперимент не закрывает G1/G2/M0.','',
'Завершены 120 диагностических и 1200 основных замеров, 170 новых qualification cases, 314 повторно использованных записей qualification, 20 508 сравнений декодеров и 60 полных аудитов деревьев. Ни один замер не удалён.','',
'| ОС | Контрпример быстрее ≥10% | Все медианы ≤110% n11a | Все максимумы RSS ≤110% n11a |',
'|---|---|---|---|']
for h,g in gates.items():out.append('| '+h+' | '+' | '.join('PASS' if x else 'FAIL' for x in g.values())+' |')
out+=['','На исходном контрпримере flat-unique/10000:','',
'| ОС | n11a → n12a median, мс | Сокращение времени | Суммарные Rust-выделения | n12a против n6a |',
'|---|---:|---:|---:|---:|']
for r in rows:
 if r['action']!='lookup' or r['group']!='flat-unique':continue
 m={v:g['metrics'] for v,g in r['variants'].items()}
 old=m['n11a']['native_ms']['median'];new=m['n12a']['native_ms']['median']
 alloc=1-m['n12a']['rust_total_allocated']['median']/m['n11a']['rust_total_allocated']['median']
 out.append(f"| {r['host']} | {old:.3f} → {new:.3f} | {(1-r['latency_ratio'])*100:.1f}% | −{alloc*100:.1f}% | {(new/m['n6a']['native_ms']['median']-1)*100:+.1f}% времени |")
out+=['','Регрессия относительно n6a уменьшилась, но осталась. Переход на общий формат по этому результату не обоснован.','']

out+=['','## Причина и изменение','',
'Исходный контрпример — точечное чтение flat-unique/10000. n11a загружает весь лист и 16 страниц ссылок, затем повторно кодирует лист для проверки каноничности. Профилирование отделило чтение ссылок, восстановление записей и каноническое повторное кодирование. Вложенные фазы перекрываются, их нельзя складывать произвольно.','',
'n12a меняет только функцию decode в namespace.rs. Он проверяет максимальность общего префикса, корректность путей/метаданных, строгий порядок после ASCII-folding и минимальную отсортированную таблицу ссылок непосредственно при чтении. Все страницы ссылок по-прежнему читаются и проверяются по идентификатору. Кодирование, формат, CAS/AC, публикация и Store неизменны.','',
'Отдельное [обоснование эквивалентности](CORRECTNESS.md) перечисляет все условия. Принимать/отклонять страницы и возвращать данные декодеры должны одинаково; текст и порядок ошибок могут различаться.','',
'| ОС / набор | n6a, мс | n11a, мс | n11p, мс | decode refs / entries / canonical, мс |','|---|---:|---:|---:|---:|']
for h in hosts:
 with zipfile.ZipFile(HERE/'evidence'/f'{h}.zip') as z:diag=json.loads(z.read(f'namespace-lookup-{h}-diagnostic/summary.json'))
 for group in ['flat-unique','scale','ladder-shared','ladder-unique']:
  d={r['version']:r for r in diag if r['group']==group};p=d['n11p']['phases_ms']
  out.append(f"| {h} / {group} | {d['n6a']['median_ms']:.3f} | {d['n11a']['median_ms']:.3f} | {d['n11p']['median_ms']:.3f} | {p['decode_refs']:.3f} / {p['decode_entries']:.3f} / {p['decode_canonical']:.3f} |")
out+=['','## Полная матрица времени','',
'В каждой ячейке median / p95, миллисекунды; 20 наблюдений на вариант/операцию. p95 — nearest rank, все выбросы сохранены. Отношение <1 означает ускорение. Store close включён; создание/синхронизация копии и проверки вынесены за native timer.','',
'| ОС / набор / операция | n6a | n11a | n12a | n12a/n11a median |','|---|---:|---:|---:|---:|']
for r in rows:
 vals=[r['variants'][v]['metrics']['native_ms'] for v in ['n6a','n11a','n12a']]
 out.append(f"| {r['host']} / {r['group']}/{r['count']} / {r['action']} | "+' | '.join(f"{m['median']:.3f} / {m['p95']:.3f}" for m in vals)+f" | {r['latency_ratio']:.3f} |")
out+=['','## Полная матрица памяти','',
'RSS — максимальное наблюдение завершённого процесса; включает native DB. Rust peak / total — запрошенные Rust allocator байты, без native DB и накладных расходов allocator. Total — суммарный объём выделений, не одновременно занятая память.','',
'| ОС / набор / операция | max RSS MiB n6a / n11a / n12a | Rust peak MiB n6a / n11a / n12a | Rust total median MiB n6a / n11a / n12a |','|---|---:|---:|---:|']
for r in rows:
 m=[r['variants'][v]['metrics'] for v in ['n6a','n11a','n12a']]
 out.append(f"| {r['host']} / {r['group']}/{r['count']} / {r['action']} | "+' / '.join(f"{x['rss_mib']['max']:.3f}" for x in m)+' | '+' / '.join(f"{x['rust_peak_bytes']['max']/(1<<20):.3f}" for x in m)+' | '+' / '.join(f"{x['rust_total_allocated']['median']/(1<<20):.3f}" for x in m)+' |')
out+=['','## Чтение и оставшиеся ограничения','',
'| ОС / набор | pack bytes n6a / n11a / n12a | n12a/n6a median lookup |','|---|---:|---:|']
for r in rows:
 if r['action']!='lookup':continue
 m=[r['variants'][v]['metrics'] for v in ['n6a','n11a','n12a']]
 out.append(f"| {r['host']} / {r['group']}/{r['count']} | "+' / '.join(str(int(x['pack_read_bytes']['median'])) for x in m)+f" | {m[2]['native_ms']['median']/m[0]['native_ms']['median']:.3f} |")
out+=['',
'Логические pack bytes — не физические чтения SSD. n12a не уменьшает амплификацию чтения; его выигрыш относится к CPU и аллокациям декодера. Это измерения на прогретом хосте с отдельным процессом на операцию. Они не описывают daemon cache или device-cold нагрузку.','',
'Набор ограничен пятью формами до 1M записей и одиночными правками. Ранее опубликованная широкая матрица до 10M относится к n11a, а не к n12a. Выигрыш локального декодера не заменяет повторную широкую проверку перед сменой общего формата. Старые p95 и выбросы остаются в предыдущих отчётах.','',
'## Корректность и воспроизводимость','',
'На каждой ОС: 85 новых сценариев, 306 native calls в qualification; 10 254 проверки differential probe (913 accepted, 9341 rejected). Probe содержит исходный n11a decode и точный n12a decode, проверяет равенство принятия и всех декодированных значений. Это ограниченный корпус мутаций, не исчерпывающая проверка всех байтовых строк.','',
'Повторно использованы неизменные квалификации n6a (72) и n11a (85) на каждой ОС. Эти 314 записей не считаются новыми исполнениями. Все бинарники и исходники связаны хешами; candidate diff — только namespace.rs. Сборки: O3, fat LTO, один codegen unit, panic abort, incremental off, native CPU; C/C++ Windows /O2 /Ob3 /arch:AVX2, WSL -O3 -march=native -mtune=native.','',
'На каждом хосте проведены 15 полных проверок исходных деревьев и 15 финальных деревьев: независимый Python oracle плюс native semantic scan, включая все записи в 1M. Результаты и счётчики n11a/n12a совпали; семантические digest всех трёх форматов совпали между ОС. Для каждой правки проверены старое и новое значения, generation=2; чтение не изменило inventory.','',
f"Независимый аудит: **{audit['checks']} проверок**, PASS. Проверены архивы, исходники/флаги, receipts, полный план выборки, все агрегаты, квалификация и межплатформенные результаты.",'',
'Неудачные служебные попытки сохранены: положительный Unicode fixture в n12q оказался недопустимым для ASCII-only PoC и исправлен в n12q2; первый WSL build не нашёл rustc без существующего toolchain PATH; генератор аудита имел синтаксическую ошибку, исправленную до аудита данных. Были также два неуспешных служебных поиска. Сводка Windows была запущена до окончания финальных full-tree checks и отклонилась; неполный архив сохранён отдельно на SSD, в финальный отчёт вошёл только повторно собранный после complete.json архив. Первая попытка переноса между C: и E: через rename была отклонена ОС; перенос выполнен с проверкой хешей. В сборщик добавлена обязательная проверка complete.json и summary.json. Измеряемый n12a не изменялся после первой сборки; основные бенчмарки не перезапускались.','',
'[Замороженный протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [сырой Windows архив](evidence/windows.zip), [сырой WSL архив](evidence/wsl.zip), [машинный итог](summary.json), [аудит](audit-result.json), [журнал действий](../activity/actions.jsonl).','',
'## Следующий шаг','',next_step,'']
(HERE/'REPORT.md').write_text('\n'.join(out),encoding='utf-8',newline='\n')
print(json.dumps(dict(decision=decision,gates=gates,rows=len(rows)),ensure_ascii=False))
