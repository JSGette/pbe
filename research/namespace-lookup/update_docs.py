import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1];s=json.loads((HERE/'summary.json').read_text());assert s['status']=='pass'
p=ROOT/'docs/architecture/RFC-001.md';text=p.read_text(encoding='utf-8');assert text.startswith('# RFC-001 v0.33:')
text=text.replace('# RFC-001 v0.33:','# RFC-001 v0.34:',1).replace('Latest follow-up:','Previous follow-up:',1)
marker='Status: research specification; no G0 approval or production implementation claim.\n';assert marker in text
text=text.replace(marker,marker+'\nLatest follow-up: [canonical validation during namespace decode](../../research/namespace-lookup/REPORT.md).\nSection 39 records the n12a candidate, differential proof and targeted performance matrix.\nFull G1/G2/M0 remain open.\n',1)
text+='''
## 39. Canonical validation during decoding (v0.34)

[Protocol](../../research/namespace-lookup/PROTOCOL.md),
[report](../../research/namespace-lookup/REPORT.md),
[correctness argument](../../research/namespace-lookup/CORRECTNESS.md),
[replay](../../research/namespace-lookup/REPLAY.md),
[audit](../../research/namespace-lookup/audit-result.json).

The flat-unique point-lookup counterexample was profiled using unchanged
n6a/n11a/n11p: 120 diagnostic timings across Windows/WSL. Both indirect
reference loading and canonical leaf reconstruction contribute to cost.
n12a changes only namespace.rs decode, checking the unique canonical form
during parsing instead of reconstructing it. Maximal common prefixes, names,
depth, metadata, ASCII-folded order, fully used sorted reference tables,
chunk shape and chunk identities remain enforced. Branch checks are unchanged.
The encoder, format identifiers, snapshots, CAS/AC and persistence are unchanged.
Error order/wording may differ; acceptance and decoded values must agree.

170 new qualification scenarios and 20508 native differential comparisons
passed. 314 unchanged qualification records were reused, not re-executed.
1200 final timings cover five shapes, lookup and single edit, 20 rotating
blocks for n6a/n11a/n12a on each host. All 60 initial/final performance trees
were fully audited against independent Python oracles and native scans.
The n11a/n12a roots, counters and logical pack reads match. Sources and
same-format results agree across hosts; semantic digests agree across formats.

Local selection requires >=10% median improvement on the counterexample,
no median latency regression >10%, and no maximum RSS regression >10%, on
both hosts in addition to correctness. This is a local research selection
rule, not a replacement for full RFC gates or a global format promotion.
The targeted matrix reaches 1M entries; earlier 10M results remain n11a-only.
All observations/outliers and preparation failures are retained. The change
reduces decoder work but does not reduce bytes read from packs.

O3/fat LTO/native CPU and SSD E:/E:-backed ext4 remain in use. Native Mac/ARM
is owner-deferred. CAS-only artifacts, default local AC, FULL/atomic heads
and absence of an output base remain unchanged. M0 and full G1/G2 remain open.
'''
text+='\nRecorded decision: '+s['decision']+'.\n\nNext bounded work: '+s['next_step']+'\n';p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/M0-GATES.md';text=p.read_text(encoding='utf-8').replace('> Актуальный эксперимент:','> Предыдущий эксперимент:',1)
text=text.replace('Следующий ограниченный эксперимент:','Предыдущий ограниченный эксперимент (завершён v0.34):',1)
text='> Актуальный эксперимент: [проверка каноничности при декодировании](namespace-lookup/REPORT.md), RFC v0.34.\n> 120 диагностических + 1200 основных замеров; 170 новых qualification cases, 20508 differential checks, 60 полных аудитов.\n> Решение: '+s['decision']+'. n6a остаётся общим базовым форматом. Полные G1/G2/M0 открыты.\n\n'+text
text+='\nСледующий ограниченный эксперимент: '+s['next_step']+'\n';p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'README.md';text=p.read_text(encoding='utf-8');marker='## M0 research branch — 2026-12-05\n\n';assert marker in text
text=text.replace(marker,marker+'- [Canonical namespace decoder: performance, memory and differential proof (Russian)](research/namespace-lookup/REPORT.md), [replay](research/namespace-lookup/REPLAY.md)\n',1).replace('Adapted RFC v0.33','Adapted RFC v0.34');p.write_text(text,encoding='utf-8',newline='\n')
p=ROOT/'research/REPORT.md';text=p.read_text(encoding='utf-8').replace('> Новый этап:','> Предыдущий этап:',1)
text='> Новый этап: [проверка каноничности при декодировании namespace](namespace-lookup/REPORT.md), RFC v0.34. 1200 основных замеров Windows/WSL, 170 новых qualification cases и 60 полных аудитов. Решение: '+s['decision']+'. M0 открыт.\n\n'+text;p.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps(dict(rfc='v0.34',decision=s['decision'],m0='incomplete')))
