import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];s=json.loads((HERE/'summary.json').read_text());assert s['status']=='pass' and s['audit']['status']=='pass'
latency='; '.join(f"{h}: deep-edit p95 {g['deep_edit_p95_ms']:.3f} ms (<=25 ms: {g['deep_edit_under_25ms']})" for h,g in s['gates'].items())
p=ROOT/'docs/architecture/RFC-001.md';text=p.read_text(encoding='utf-8');assert text.startswith('# RFC-001 v0.31:')
text=text.replace('# RFC-001 v0.31:','# RFC-001 v0.32:',1).replace('Latest follow-up:','Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n';assert marker in text
text=text.replace(marker,marker+'\nLatest follow-up: [complete-component prefix validation](../../research/namespace-prefix/REPORT.md).\nSection 37 qualifies a same-format local optimization; full G1/G2/M0 remain open.\n',1)
text+='''
## 37. Reuse validation of identical complete path components (v0.32)

[Protocol](../../research/namespace-prefix/PROTOCOL.md),
[full report](../../research/namespace-prefix/REPORT.md),
[replay](../../research/namespace-prefix/REPLAY.md),
[independent audit](../../research/namespace-prefix/audit-result.json).

n11a changes only namespace.rs relative to n10a. A private per-leaf validator
retains slash boundary offsets only within the recomputed exact byte common
prefix of the previous accepted path. The changed/partial component and suffix
are fully validated. Global byte/depth limits, metadata, ordering/alias rules
and canonical byte/ref checks remain. No stored front-code length is trusted
as proof; failure aborts the leaf. The helper allocates a bounded vector;
it does not cache across leaves, roots, processes or operations.

n10a/n10p are immutable unprofiled/profiled controls; n11p applies the same
nested phase measurements to the candidate. Unprofiled pairs decide performance.
The independent exact-source native differential proof checks identical Result
values and error text on 227073 transitions plus 2046 deep ladder entries per
host. Component checks on the ladder fall from 1048575 to 3069. This is finite
evidence plus the complete-component invariant, not exhaustive path enumeration.

Completed 640 new timings, 340 new full-suite cases plus 340 reused immutable
control cases, 160 decoder injection cases and 40 full performance-tree audits.
Windows and WSL use E:-backed SSD storage and O3/fat LTO/native CPU flags.
All variants and hosts agree on roots, structural counters and semantic digests.
Native Mac/ARM remains owner-deferred. CAS-only artifacts, default local AC,
checkpoint durability and the lack of output base are unchanged.
'''
text+='\nLocal decision: '+s['decision']+'. '+latency+'.\n'
text+='''
The 25 ms criterion is unchanged. A latency pass for this frozen deep-edit
corpus does not close G1 or promote the n9/n10/n11 research format over n6a.
Next: broad n6a/n11a comparison across earlier depth/cardinality and 10M-entry
corpora before selecting the common format. Full parent/traversal/BUILD/overlay,
source ingress/provenance, capability matrix and separate G2-G4 gates remain
open. These namespace microbenchmarks do not update complete-build/Bazel claims.
'''
p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';text=p.read_text(encoding='utf-8');assert 'namespace-prefix/REPORT.md' not in text
block='''> Актуальный эксперимент: [переиспользование проверки общих компонентов пути](namespace-prefix/REPORT.md), RFC v0.32.
> 640 замеров, 340 новых и 340 повторно использованных qualification cases,
> 160 проверок декодера и 40 полных аудитов Windows/WSL.
> На каждой ОС: 227073 перехода + 2046 путей лестницы; ответы и ошибки совпали.
'''
block+='> '+latency+'. Решение: '+s['decision']+'. Полные G1/G2/M0 открыты.\n\n'
text=block+text
text=text.replace('далее повторная проверка общих префиксов, полный SourceFs,','проверка общих префиксов [завершена](namespace-prefix/REPORT.md); далее широкое сравнение n6a/n11a, полный SourceFs,')
text=text.replace('Порог 25 мс сохранён. Полный parent/traversal/BUILD/overlay','[Prefix study](namespace-prefix/REPORT.md): '+latency+'. Выбор общего формата ещё требует широкой матрицы n6a/n11a. Порог 25 мс сохранён. Полный parent/traversal/BUILD/overlay')
p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'README.md';text=p.read_text(encoding='utf-8');marker='## M0 research branch — 2026-12-05\n\n';assert marker in text
text=text.replace(marker,marker+'- [Complete-component prefix validation: correctness, timing and memory](research/namespace-prefix/REPORT.md), [replay](research/namespace-prefix/REPLAY.md)\n',1)
text=text.replace('Adapted RFC v0.28','Adapted RFC v0.32');p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';text=p.read_text(encoding='utf-8').replace('> Новый этап:','> Предыдущий этап:',1)
text='> Новый этап: [проверка общих компонентов пути](namespace-prefix/REPORT.md), RFC v0.32. 640 замеров и полный набор correctness на Windows/WSL. '+latency+'. Полные G1/G2/M0 открыты.\n\n'+text
p.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps(dict(rfc='v0.32',decision=s['decision'],gates=s['gates'],m0='incomplete')))
