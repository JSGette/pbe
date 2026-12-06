import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];s=json.loads((HERE/'summary.json').read_text());assert s['status']=='pass' and s['audit']['status']=='pass'
latency='; '.join(f"{h}: deep-edit p95 {g['deep_edit_p95_ms']:.3f} ms (<=25 ms: {g['deep_edit_p95_under_25ms']})" for h,g in s['gates'].items())
p=ROOT/'docs/architecture/RFC-001.md';text=p.read_text(encoding='utf-8');assert text.startswith('# RFC-001 v0.32:')
text=text.replace('# RFC-001 v0.32:','# RFC-001 v0.33:',1).replace('Latest follow-up:','Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n';assert marker in text
text=text.replace(marker,marker+'\nLatest follow-up: [broad n6a/n11a format comparison](../../research/namespace-format/REPORT.md).\nSection 38 records the complete depth/cardinality/10M corpus and conservative format decision.\nFull G1/G2/M0 remain open.\n',1)
text+='''
## 38. Broad retained-format versus complete candidate comparison (v0.33)

[Protocol](../../research/namespace-format/PROTOCOL.md),
[full report](../../research/namespace-format/REPORT.md),
[replay](../../research/namespace-format/REPLAY.md),
[independent audit](../../research/namespace-format/audit-result.json).

No native implementation or binary changed in this slice. Immutable n6a
(retained common-format baseline) is compared with immutable n11a (front-coded
2048-entry leaves, bounded reference pages, allocation-free source-name checks
and complete-component prefix validation). Five source files differ; store,
checkpoint policy, phase implementation and compiler profiles are identical.
This is the effect of the complete candidate, not an isolated codec effect.

Completed 800 fresh timings on Windows/WSL: five blocks of 28 operations for
two variants per host, plus 30 alternating pairs of deep unique edit AND lookup.
The corpus covers shared/unique ladders 64/512/1024, directory chain 1024,
flat shared 10k/1M/10M with edits k=1/100/10000, and flat unique 10k.
All 88 source/final performance trees were fully checked against independent
format-specific oracles and native semantic scans. Four foreign-format reads
were rejected. Same-version roots/counters agree across hosts; semantic
digests agree across formats. Snapshot IDs intentionally differ.

314 prior qualification records were reused only after source, binary and
qualification hash checks; no new qualification execution is claimed.
O3/fat LTO/native CPU flags and SSD E:/E:-backed ext4 remain mandatory for these
measurements. Timings retain all outliers and include Store close. Native
Mac/ARM remains owner-deferred. CAS-only artifacts, default local AC,
FULL/atomic heads and absence of an output base remain unchanged.

The conservative experiment selection rule requires improved deep medians,
every matrix median <=1.10x baseline, every matrix peak RSS <=1.25x baseline,
and deep-edit p95 <=25 ms on both hosts, in addition to correctness.
These comparison tolerances are not new mandatory RFC gates and do not
replace the original 25 ms criterion or full G1/G2/M0 acceptance.
'''
text+='\nRecorded decision: '+s['decision']+'. '+latency+'.\n'
text+='\nNext bounded work: '+s['next_step']+'\n'
text+='\nFull SourceFs/ingress/capability semantics, owner-complete ByteBudget and separate G2-G4 obligations remain open. Namespace microbenchmarks do not update complete-build/Bazel claims.\n'
p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';text=p.read_text(encoding='utf-8');assert 'namespace-format/REPORT.md' not in text
block='> Актуальный эксперимент: [широкое сравнение n6a/n11a до 10M записей](namespace-format/REPORT.md), RFC v0.33.\n> 800 новых замеров, 314 повторно использованных qualification records, 88 полных аудитов и 4 проверки несовместимости.\n> Решение: '+s['decision']+'. '+latency+'. Полные G1/G2/M0 открыты.\n\n'
text=block+text.replace('далее широкое сравнение n6a/n11a, полный SourceFs,','широкое сравнение n6a/n11a [завершено](namespace-format/REPORT.md); далее полный SourceFs,')
text=text.replace('Выбор общего формата ещё требует широкой матрицы n6a/n11a.','[Широкая матрица n6a/n11a](namespace-format/REPORT.md) завершена; решение: '+s['decision']+'.')
text+='\nСледующий ограниченный эксперимент: '+s['next_step']+'\n';p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'README.md';text=p.read_text(encoding='utf-8');marker='## M0 research branch — 2026-12-05\n\n';assert marker in text
text=text.replace(marker,marker+'- [Broad n6a/n11a format comparison through 10M entries (Russian)](research/namespace-format/REPORT.md), [replay](research/namespace-format/REPLAY.md)\n',1).replace('Adapted RFC v0.32','Adapted RFC v0.33');p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';text=p.read_text(encoding='utf-8').replace('> Новый этап:','> Предыдущий этап:',1)
text='> Новый этап: [широкое сравнение форматов namespace](namespace-format/REPORT.md), RFC v0.33. 800 замеров Windows/WSL до 10M записей и 88 полных аудитов. Решение: '+s['decision']+'. Полные G1/G2/M0 открыты.\n\n'+text;p.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps(dict(rfc='v0.33',decision=s['decision'],gates=s['gates'],m0='incomplete')))
