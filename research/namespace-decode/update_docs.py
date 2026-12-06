import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];summary=json.loads((HERE/'summary.json').read_text());assert summary['audit']['status']=='pass'
p=ROOT/'docs/architecture/RFC-001.md';s=p.read_text(encoding='utf-8');assert s.startswith('# RFC-001 v0.30:');s=s.replace('# RFC-001 v0.30:','# RFC-001 v0.31:',1).replace('Latest follow-up:','Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n';assert marker in s
s=s.replace(marker,marker+'\nLatest follow-up: [namespace decode and allocation-free name validation](../../research/namespace-decode/REPORT.md).\nSection 36 isolates path validation cost and qualifies a same-format local optimization.\nFull G1/G2/M0 remain open.\n',1)
s+='''
## 36. Namespace decode and allocation-free source-name checks (v0.31)

[Protocol](../../research/namespace-decode/PROTOCOL.md),
[report](../../research/namespace-decode/REPORT.md),
[replay](../../research/namespace-decode/REPLAY.md),
[independent audit](../../research/namespace-decode/audit-result.json).

Completed 40 pilot and 640 final edit/lookup samples on Windows/WSL,
510 new qualification cases plus 170 reused immutable n9a control cases,
42 full tree audits and 951581 native differential name checks per host.
O3/fat LTO/native CPU and the E:-backed SSD remain mandatory for these results.
Native Mac/ARM remains owner-deferred.

n9p adds nested decode/ref/entry/canonical/path timing to n9a. Pilot path
validation consumes about 89% of deep lookup native time on both hosts;
its ratio to canonical decode is 93–94%. The path timer includes all calls,
including the requested key; ratios are not exclusive phase partitions.
The fixed candidate gate was met before optimization was implemented.

n10a changes only source_validation.rs: reserved-name matching uses borrowed
ASCII case-insensitive comparisons instead of an allocated uppercase String.
All allowed-character, 128-byte component, dot, reserved-stem and path bounds
remain unchanged. n10p adds the same instrumentation as n9p. The native
differential probe extracts exact old/new built source functions; all 951581
answers agree, old counted allocations are 626340 and new allocations zero.
This finite corpus is supplemented by local comparison equivalence; it is
not exhaustive over every possible 128-byte name.

The complete n9a qualification suite passes for all three new binaries on
both hosts: malformed pages/refs, boundaries, canonical edits/revert,
head fencing, retained roots, GC/relocation, held readers, action/local-AC
resolution and process-crash recovery. The optimizer preserves every native
source file except the shared name validator. There is no format migration:
same-format roots, CAS-ID, values, generation and algorithm counters agree
across all variants and hosts. This does not promote n9a over the n6a common
format reference; it qualifies a local implementation improvement.

Performance authority is uninstrumented n9a vs n10a. The final matrix has
five rotating blocks over deep shared/unique ladders, flat unique 10k and
flat shared 1M with k=1/100/10000. Thirty alternating pairs per operation
measure deepest unique-ladder edit and lookup tails. Profiled pairs expose
remaining cost and timer overhead; nested phase times must not be summed.
All observations are retained. The narrower matrix makes no new 10M claim.

Rust allocation counts/bytes, live memory and OS RSS are distinct. Eliminating
small transient allocations need not reduce peak RSS. Native time includes
Store close; OS time includes process launch; clone/fsync and verification
are outside native time. No power-loss or physical-device-cold claim is made.
The 25 ms deep-edit gate and separate SourceFs/ingress, ByteBudget, composition
and stress/soak obligations remain. CAS-only artifacts and default local AC
remain, with no output-base. Next probe: avoid redundant validation of shared
path prefixes while proving the same acceptance/rejection semantics.
'''
for h,v in summary['hosts'].items():
    groups={g['action']:g for g in v['groups'] if g['study']=='tail' and g['version']=='n10a'};e=groups['edit']['metrics']['native_ms'];r=groups['lookup']['metrics']['native_ms'];s+=f"\nMeasured {h} n10a: edit median {e['median']:.3f} ms / p95 {e['p95']:.3f} ms; lookup median {r['median']:.3f} ms / p95 {r['p95']:.3f} ms. Deep-edit 25 ms criterion: {'met' if summary['deep_tail_p95_25ms'][h] else 'not met'}; full G1 remains open.\n"
p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';s=p.read_text(encoding='utf-8').replace('Последний завершённый эксперимент:','Предыдущий завершённый эксперимент:',1)
note='''Последний завершённый эксперимент: [декодирование и проверка имён](namespace-decode/REPORT.md),
RFC v0.31. 680 замеров, 510 новых qualification cases и 170 reused cases,
42 полных аудита; 951581 имя на каждой ОС проверено старой и новой функцией.
Выделение uppercase String устранено без изменения правил и CAS-ID.
Сравнение непрофилированных n9a/n10a и стоимость таймеров приведены отдельно.
Оптимизация проверки имён принята локально; выбор общего disk format и полные
G1/G2/M0 остаются открытыми.

'''
s=s.replace('## Ворота\n',note+'## Ворота\n',1)
old='следующий probe должен разделить decode/validation/ref-read затраты.'
new='[Decode study](namespace-decode/REPORT.md) выделил проверку путей (~89% lookup) и квалифицировал n10a без аллокаций в name_valid; остаточная задержка и полная семантика ещё требуют работы.'
assert old in s;s=s.replace(old,new).replace('далее стоимость decode/lookup глубоких путей, полный SourceFs,','далее повторная проверка общих префиксов, полный SourceFs,');p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'README.md';s=p.read_text(encoding='utf-8');i=s.index('- [');s=s[:i]+'- [Namespace decode and allocation-free name validation (Russian)](research/namespace-decode/REPORT.md), [replay](research/namespace-decode/REPLAY.md)\n'+s[i:];p.write_text(s,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';s=p.read_text(encoding='utf-8').replace('> Новый этап:','> Предыдущий этап:',1);p.write_text('> Новый этап: [профилирование namespace и проверка имён без аллокаций](namespace-decode/REPORT.md), RFC v0.31. 680 замеров Windows/WSL, нативная проверка эквивалентности и тот же формат CAS. Полные G1/G2/M0 открыты.\n\n'+s,encoding='utf-8',newline='\n');print('Updated RFC v0.31 and M0 ledger')
