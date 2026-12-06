"""Advance only the audited bridge; preserve full M0 NO-GO and numerical misses."""
import json
from pathlib import Path
here=Path(__file__).parent;root=here.parents[1];s=json.loads((here/'summary.json').read_text());assert s['status']=='pass' and s['scale_gate']
def write(p,v):(root/p).write_text(v,encoding='utf-8',newline='\n')
def read(p):return (root/p).read_text(encoding='utf-8')
def replace(p,old,new):
    t=read(p);assert t.count(old)==1,(p,old);write(p,t.replace(old,new))
def prepend(p,v):
    t=read(p);assert v not in t;write(p,v+'\n\n'+t)
result='; '.join(f"{host}: max RSS growth {(max(g['ratio'] for g in h['growth'])-1)*100:.3f}%, 100M full reads min {h['full_read_100m_min_per_second']:.0f}/s ({'PASS' if h['full_read_reference']['pass_all_100m_blocks'] else 'FAIL'} against100k/s)" for host,h in s['hosts'].items())
note='> Новый этап: [CAS256 до100M и миллионные графы](cas-scale/REPORT.md), RFC v0.37. '+result+'. Ограниченный P05 scale bridge завершён; полный G2/G0 открыт.'
for p in ['research/REPORT.md','research/M0-GATES.md']:prepend(p,note)
replace('README.md','- [Shared RAM admission:', '- [CAS256 through100M records and million-node graphs](research/cas-scale/REPORT.md), [replay](research/cas-scale/REPLAY.md)\n- [Shared RAM admission:')
replace('README.md','Adapted RFC v0.36','Adapted RFC v0.37')
replace('docs/architecture/RFC-001.md','# RFC-001 v0.36:','# RFC-001 v0.37:')
replace('docs/architecture/RFC-001.md','Latest follow-up: [shared RAM admission in the minimal composition]', 'Latest follow-up: [actual CAS256 scale and million-node graphs](../../research/cas-scale/REPORT.md).\nSection 42 closes the finite P05 scale bridge; throughput misses and full G2/G0 remain open.\n\nPrevious follow-up: [shared RAM admission in the minimal composition]')
section='''
## 42. Actual CAS256 inventory and streamable million-node demand (v0.37)

sc2 reuses immutable b4 budget/worker/evaluator/storage kernels. Bounded seed
and reaping batches, indexed GC mark pages and a forward sweep cursor allow
the finite composition to handle real million-node demand. Canonical CAS-ID,
pack-before-index/FULL publication, local AC and lifetime locks are preserved.
See [protocol](../../research/cas-scale/PROTOCOL.md),
[report](../../research/cas-scale/REPORT.md) and
[independent audit](../../research/cas-scale/summary.json).

Each host stores actual1M,10M,100M unrelated SHA256-identified records. Three
blocks per fixed demand1k/10k and1/64 requesters prove <=10% peak-RSS growth
from1M to100M and <=512MiB native process RSS. Exact hits authorize only
records/bindings and never enter the evaluator. Three million-demand graphs
(chain, fanout, shared fanin) complete with64 subscribers and exact roots and
producer counts on the same100M catalog. A separate1M noise +1M referenced
chain proves transitive mark/sweep, relocation and release, with a full
independent catalog oracle. It does not measure100M GC latency.

Q256GiB is a logical disk policy, with64GiB metadata envelope/16GiB main-index
arena, not physical allocation. Actual store files at100M occupy about12.26GiB.
SQLite hard heap is128MiB and cache target64MiB within the512MiB RAM profile.
The b4 admission remains coarse finite-component reservations, not a universal
per-object allocator or a budget for arbitrary child processes/OS file cache.

RESULT

All three full-read blocks and warmups remain in the report. The100k/s threshold
is unchanged; Windows misses it in this CAS256 warmed profile. The prior8-byte
adapter result cannot qualify the new schema. This study has no paired complete
CAS256/RocksDB lifecycle control and does not change the reference backend.

Sorted corpus prefixes restrict the1M/10M key ranges;100M covers the complete
corpus. The experiment establishes fixed-demand inventory growth, not random
ingest economics. Query preload/open are outside read_ns; total native timing
and independent RSS remain available. Warmed reads are not cold/device proof.

Decision: complete-sc2-scale-bridge. Each host passes17 new crash/streaming groups
and34 composition regression groups. Source hashes preserve only unchanged b4
evidence; they do not automatically inherit qualification from legacy adapters.
The finite P05 obligation is complete; full G2/G0/M0 remains open, including
the explicit Windows full-read miss and composition/cold/lifecycle boundaries.
Next mandatory priority is G1/G4 coherence/causal execution, then G5/G6 decisions
and applicable stress/G0 review. Optional namespace tuning stays frozen.
Native Mac/ARM is owner-deferred. This is not a24-hour soak. CAS-only artifacts,
default local AC and absence of an output base remain the design contract.
'''.replace('RESULT',result+'.')
write('docs/architecture/RFC-001.md',read('docs/architecture/RFC-001.md').rstrip()+'\n'+section)
replace('research/M0-GATES.md','Окончательный disk format, квалификация новой схемы до100M, scheduler admission/fairness и менее расточительный reserve ещё открыты.', '[sc2 scale bridge](cas-scale/REPORT.md) квалифицировал actual CAS256 inventory1M→100M и миллионные chain/fanout/fanin при512MiB; RSS growth≤10% на обеих ОС. Windows full-read при100M остаётся ниже100k/s. Окончательный disk format, полная composition/fairness и менее расточительный reserve ещё открыты.')
replace('research/M0-GATES.md','1. Закрывать G2 отдельными доказательствами P04, P03, P05. Сначала использовать', '1. Конечный G2/P05 scale bridge [завершён](cas-scale/REPORT.md); Windows CAS256 full-read miss остаётся явным критерием. Оставшиеся G2 доказательства согласовать с G1/G4 composition, не повторяя завершённые масштабные серии. Использовать')
summary='> Обновление v0.37: [actual CAS256 scale bridge](../cas-scale/REPORT.md) завершён:1M→100M, RSS growth≤10%, streamable1M chain/fanout/fanin и million closure/GC на Windows/WSL. Windows full-read <100k/s остаётся FAIL; общий G2 открыт. Следующий приоритет — G1/G4 coherence/causal execution; повторять закрытые масштабные серии не требуется.'
for p in ['research/m0-closure/PLAN.md','research/m0-closure/NEXT-G2.md']:prepend(p,summary)
replace('research/m0-closure/PLAN.md','Shared256-bit CAS scale remains a separate bridge; no blanket G2 pass.', 'The separate [CAS256 bridge](../cas-scale/REPORT.md) is complete; Windows100M full-read threshold is a recorded miss, not a blanket G2 pass.')
replace('research/m0-closure/PLAN.md','Reconcile latest qualified paths; close remaining ownership/admission and composition proofs rather than re-running unchanged reader studies.', 'Finite b4 admission and sc2 million-demand/inventory-growth proofs are complete. Preserve their scoped decisions; reconcile remaining composition/fairness and explicit throughput miss with G1/G4 evidence.')
replace('research/m0-closure/PLAN.md','Next: priority2 ownership/admission and cancel/GC in the minimal composition.', 'Next: priority3 source coherence and causal execution; do not rerun completed finite admission/scale proofs. Full G2 still needs the explicit throughput/composition decision.')
replace('research/m0-closure/PLAN.md','Next mandatory proof boundary: [shared budget and ownership](NEXT-G2.md).', 'Completed finite G2 proof boundary and remaining limits: [shared budget and ownership](NEXT-G2.md). Active priority: G1/G4 coherence and causal execution.')
replace('research/m0-closure/NEXT-G2.md','# Следующий обязательный пакет: общий бюджет и владение', '# G2: исходная граница доказательства и завершённый finite bridge')
replace('research/m0-closure/NEXT-G2.md','Этот мост должен иметь собственное доказательство либо оставаться явно открытым.', 'Собственное [sc2 доказательство](../cas-scale/REPORT.md) теперь завершено для fixed-demand/million-graph scope; оно сохраняет Windows throughput miss и не закрывает G2 целиком.')
prepend('research/g2suite/ACCEPTANCE.md',summary)
write('research/g2suite/ADR-002.md',read('research/g2suite/ADR-002.md').rstrip()+'''\n\n## CAS256 scale bridge v0.37

[sc2](../cas-scale/REPORT.md) проверяет новую shared256-bit схему на actual100M,
миллионные demanded graphs и transitive closure/GC с общим finite b4 admission.
Фиксированный sparse demand сохраняет RSS growth<=10% на обеих ОС.
'''+result+'''.
Windows full-read miss сохранён; порог не снижен. Отсутствие парного полного
CAS256 lifecycle контроля не даёт нового решения о смене backend. SQLite
остаётся reference, RocksDB — воспроизводимой альтернативой. Этот результат
закрывает finite scale bridge, но не полный G2/cold/device/power-loss scope.
''')
print('Updated RFC v0.37, acceptance, closure plan and ADR without blanket gate promotion')
