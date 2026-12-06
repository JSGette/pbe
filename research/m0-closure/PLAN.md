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
| 1 — G2/P03 | Selected store meets full-read/write economics and bounded lifecycle | Follow-up completed: `adopt-pg1-adapter`; see [measured adapter scope](../p03-gate/REPORT.md). Shared256-bit CAS scale remains a separate bridge; no blanket G2 pass. |
| 2 — G2/P04–P05 | Zero exact-hit semantic work, bounded sparse/deep graph, cancel/GC safety | Reconcile latest qualified paths; close remaining ownership/admission and composition proofs rather than re-running unchanged reader studies. |
| 3 — G1/G4 | Coherent sealed source, portable contract, causal overlap, independent producer/cancel | Reuse existing source→action→CAS/AC PoC; target source coherence and causal/ownership gaps. No general production frontend expansion. |
| 4 — G3/G5/G6 | Explicit reuse decision, supported language/telemetry scope, component decisions | Make measured adopt/retain/defer decisions. G3 permits justified deferral; other required gates do not silently become optional. |
| 5 — G0 | Applicable stress evidence, composition, ADR/risks and review | Freeze composition, run missing stress cases and review exact pass/fail/unavailable statuses. S14 duration follows original conditional M0 wording; no 24h production-stability claim from a shorter run. |

Each completed obligation stops further work on that obligation. A failed gate
gets a bounded redesign decision. The final ledger must distinguish an actual
required failure, an evidence gap, an optional improvement and owner-deferred
platform validation. Local completion is not four-host G0 approval.

P03 follow-up completed: [report](../p03-gate/REPORT.md), `adopt-pg1-adapter`.
Next: priority2 ownership/admission and cancel/GC in the minimal composition.
G3 generalized reuse has an explicit [scope deferral](DECISIONS.md).

Next mandatory proof boundary: [shared budget and ownership](NEXT-G2.md).
