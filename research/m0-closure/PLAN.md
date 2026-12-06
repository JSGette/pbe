> Обновление v0.37: [actual CAS256 scale bridge](../cas-scale/REPORT.md) завершён:1M→100M, RSS growth≤10%, streamable1M chain/fanout/fanin и million closure/GC на Windows/WSL. Windows full-read <100k/s остаётся FAIL; общий G2 открыт. Следующий приоритет — G1/G4 coherence/causal execution; повторять закрытые масштабные серии не требуется.

> Обновление v0.36: [b4 finite admission](../budget/REPORT.md) квалифицирован. Общий ledger, native hard limit и cancel/GC/retry proof выполнены в указанном ограниченном объеме. Следующий приоритет — streamable1M и CAS256 inventory1M→100M; прежние обязательства ниже сохраняются за пределами доказанного пути.

# M0 closure priority — owner direction after RFC v0.34

Owner instructed to freeze namespace optimization and finish mandatory M0 work.
n12a is retained as a qualified local decoder candidate; n6a remains the common
format reference. Flat lookup read amplification is a documented limitation,
not an extra M0 gate. No further namespace micro-optimization is scheduled.

Scope follows original v0.4 §§15.4, 15.8, 16. M0 is minimal research/PoC and a
reviewed architectural decision. Production implementations belong to M1+.
Windows/WSL work continues; native Mac/ARM remains owner-deferred, never PASS.
No numerical criterion is relaxed to relabel an observed failure.

| Priority | Mandatory evidence | Smallest next proof / decision |
|---|---|---|
| 1 — G2/P03 | Selected store meets full-read/write economics and bounded lifecycle | Follow-up completed: `adopt-pg1-adapter`; see [measured adapter scope](../p03-gate/REPORT.md). The separate [CAS256 bridge](../cas-scale/REPORT.md) is complete; Windows100M full-read threshold is a recorded miss, not a blanket G2 pass. |
| 2 — G2/P04–P05 | Zero exact-hit semantic work, bounded sparse/deep graph, cancel/GC safety | Finite b4 admission and sc2 million-demand/inventory-growth proofs are complete. Preserve their scoped decisions; reconcile remaining composition/fairness and explicit throughput miss with G1/G4 evidence. |
| 3 — G1/G4 | Coherent sealed source, portable contract, causal overlap, independent producer/cancel | Reuse existing source→action→CAS/AC PoC; target source coherence and causal/ownership gaps. No general production frontend expansion. |
| 4 — G3/G5/G6 | Explicit reuse decision, supported language/telemetry scope, component decisions | Make measured adopt/retain/defer decisions. G3 permits justified deferral; other required gates do not silently become optional. |
| 5 — G0 | Applicable stress evidence, composition, ADR/risks and review | Freeze composition, run missing stress cases and review exact pass/fail/unavailable statuses. S14 duration follows original conditional M0 wording; no 24h production-stability claim from a shorter run. |

Each completed obligation stops further work on that obligation. A failed gate
gets a bounded redesign decision. The final ledger must distinguish an actual
required failure, an evidence gap, an optional improvement and owner-deferred
platform validation. Local completion is not four-host G0 approval.

P03 follow-up completed: [report](../p03-gate/REPORT.md), `adopt-pg1-adapter`.
Next: priority3 source coherence and causal execution; do not rerun completed finite admission/scale proofs. Full G2 still needs the explicit throughput/composition decision.
G3 generalized reuse has an explicit [scope deferral](DECISIONS.md).

Completed finite G2 proof boundary and remaining limits: [shared budget and ownership](NEXT-G2.md). Active priority: G1/G4 coherence and causal execution.
