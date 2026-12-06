"""Generate complete tables from audited immutable campaign summaries."""
import json
from pathlib import Path
HERE=Path(__file__).parent
hosts={h:json.loads((HERE/f'{h}-final-summary.json').read_text()) for h in ['windows','wsl']}
audit=json.loads((HERE/'audit-result.json').read_text());assert audit['status']=='pass'
def find(h,study,v,action,group='ladder-unique',count=1024,k=None):
 return next(g for g in hosts[h]['groups'] if g['study']==study and g['version']==v and g['action']==action and g['group']==group and g['count']==count and (k is None or g['k']==k))
def metric(g,key='native_ms',part='median'):return g['metrics'][key][part]
comparisons=[];controls=[];phases=[];gates={}
for h in hosts:
 for action in ['edit','lookup']:
  old=find(h,'tail','n10a',action);new=find(h,'tail','n11a',action)
  comparisons.append(dict(host=h,action=action,old=old,new=new,speedup=metric(old)/metric(new)))
 for old in hosts[h]['groups']:
  if old['study']=='matrix' and old['version']=='n10a':
   new=find(h,'matrix','n11a',old['action'],old['group'],old['count'],old['k'])
   controls.append(dict(host=h,action=old['action'],group=old['group'],count=old['count'],k=old['k'],old_ms=metric(old),new_ms=metric(new),ratio=metric(new)/metric(old)))
 gates[h]=dict(deep_edit_p95_ms=metric(find(h,'tail','n11a','edit'),part='p95'),deep_edit_under_25ms=metric(find(h,'tail','n11a','edit'),part='p95')<=25,controls_within_10percent=all(c['ratio']<=1.1 for c in controls if c['host']==h),deep_medians_improve=all(c['speedup']>1 for c in comparisons if c['host']==h))
adopt=all(v['controls_within_10percent'] and v['deep_medians_improve'] for v in gates.values())
summary=dict(status='pass',samples=640,new_qualification_cases=340,reused_qualification_cases=340,decoder_cases=160,full_tree_audits=40,validator_cases_per_host=227073,ladder_cases_per_host=2046,decision='adopt-local-prefix-validation' if adopt else 'retain-candidate-with-regression',gates=gates,comparisons=comparisons,controls=controls,audit=audit,m0='incomplete')
(HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
lines=['# Namespace prefix validation: complete experiment report','',
'Parent 6144d1e; RFC v0.32. Frozen protocol, O3/fat LTO/native CPU, Windows x86_64 on E: and WSL x86_64 on E:-backed ext4. Native Mac/ARM remains owner-deferred. This report covers namespace microbenchmarks, not complete build or Bazel performance.','',
'## Decision and scope','',f"Decision: **{summary['decision']}**. Correctness passed; the predeclared median/negative-control gate is evaluated below. This is a local optimization of the n9/n10 research format, not a promotion over the retained n6a common-format baseline. G1/G2/M0 remain open.",'',
'[Protocol](PROTOCOL.md), [replay](REPLAY.md), [machine summary](summary.json), [independent audit](audit-result.json), [action journal](../activity/actions.jsonl).','',
'## Mechanism and correctness argument','',
'Prior n10p evidence placed path validation at 12.658/13.547 ms of 18.202/17.081 ms deep lookup on Windows/WSL. Source inspection showed that leaf encoding recomputed every component validation even though it already found the byte common prefix for front coding. This evidence preceded implementation and the frozen timing corpus.','',
'n11a changes only namespace.rs. A private per-leaf vector stores offsets immediately after slash separators of the previous accepted path. Only offsets within the recomputed exact byte common prefix are retained. The suffix starts at the last retained boundary: the changed or partial component is always validated in full. Global nonempty/4096-byte/1024-component limits remain; metadata validation is factored once and ordering, aliases, record refs and canonical re-encoding checks remain. No stored front-code prefix is trusted as proof. Any error aborts the leaf; no state crosses leaves, snapshots or operations.','',
'Proof invariant: every retained component is byte-identical to a previously validated complete component; its boundary contributes exactly one to total depth. All remaining components pass the unchanged allocation-free name validator. Initial state is empty, and a successful call rebuilds all suffix boundaries. The native differential probe checks exact Result/error-text equality; it is finite evidence, not exhaustive enumeration of all legal paths.','',
'n10p/n11p retain existing nested timers; n11p additionally times the new path-validation entry at the same phase ID. n10a/n11a without those timers determine performance. All sources, controls, compile flags and per-call receipts are archived.','',
'## Deep unique ladder: authoritative 30-sample pairs','',
'Each row is 30 measurements per variant, alternating order, depth 1024 / 2046 entries. p95 uses nearest rank. All observations and outliers are retained.','',
'| Host | Operation | n10a median / p95 ms | n11a median / p95 ms | Median speedup | n10a / n11a max RSS MiB |','|---|---|---:|---:|---:|---:|']
for c in comparisons:
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['action']} | {metric(a):.3f} / {metric(a,part='p95'):.3f} | {metric(b):.3f} / {metric(b,part='p95'):.3f} | {c['speedup']:.2f}x | {metric(a,'rss_mib','max'):.3f} / {metric(b,'rss_mib','max'):.3f} |")
lines+=['','| Host | Deep edit p95 ms | <=25 ms | Deep medians improve | All matrix ratios <=1.10 |','|---|---:|---|---|---|']
for h,g in gates.items():lines.append(f"| {h} | {g['deep_edit_p95_ms']:.3f} | {g['deep_edit_under_25ms']} | {g['deep_medians_improve']} | {g['controls_within_10percent']} |")
lines+=['','Passing the deep-edit latency criterion here does not close G1 or M0. The threshold is unchanged; the broader corpus, common-format decision and semantic/capability obligations remain separate.','',
'## Memory and allocations','',
'| Host | Operation | n10a / n11a median Rust peak MiB | n10a / n11a median cumulative allocated MiB |','|---|---|---|']
for c in comparisons:
 a,b=c['old'],c['new'];lines.append(f"| {c['host']} | {c['action']} | {metric(a,'rust_peak_bytes')/2**20:.4f} / {metric(b,'rust_peak_bytes')/2**20:.4f} | {metric(a,'rust_total_allocated')/2**20:.4f} / {metric(b,'rust_total_allocated')/2**20:.4f} |")
lines+=['','The new boundary vector allocates; this is not an allocation-free path validator. Its maximum length is 1023 offsets (at most 1024 capacity here). Decoded strings and records still dominate live memory. Rust live peak, cumulative allocated bytes, OS RSS and pending-record bounds are distinct; no owner-complete ByteBudget claim is made.','',
'## Negative controls and matrix comparisons','',
'Five rotating blocks per variant; these medians are regression controls, not precise tail estimates. Ratio is n11a/n10a.','',
'| Host | Shape / entries | Operation / k | n10a ms | n11a ms | Ratio |','|---|---|---|---:|---:|---:|']
for c in controls:lines.append(f"| {c['host']} | {c['group']} / {c['count']} | {c['action']} / {c['k']} | {c['old_ms']:.3f} | {c['new_ms']:.3f} | {c['ratio']:.3f} |")
lines+=['','## Post-hoc latency investigation','',
'Windows tail blocks 22–29 show a correlated late latency increase in both controls and candidates. The original 30-observation acceptance set is unchanged; no outliers are discarded or replaced. Existing phase traces locate substantial delay in durable publication/close, but do not establish the underlying device, scheduling or competing-process cause. Windows process CPU is quantized and can be zero for short operations.','',
'The table shows the largest edit observation of each unprofiled variant, selected after measurement for diagnosis only. Nested phases overlap and must not be summed.','',
'| Host | Variant / block | Native ms | Namespace work ms | Index commit ms | Pack sync ms | Store close ms |','|---|---|---:|---:|---:|---:|---:|']
for h in hosts:
 diagnostics=json.loads((HERE/f'{h}-tail-diagnostics.json').read_text())
 for v in ['n10a','n11a']:
  worst=max((r for r in diagnostics['observations'] if r['version']==v and r['action']=='edit'),key=lambda r:r['native_ns']);t=worst['phase_trace']
  lines.append(f"| {h} | {v} / {worst['block']} | {worst['native_ns']/1e6:.3f} | {t['namespace_work']['ns']/1e6:.3f} | {t['index_commit']['ns']/1e6:.3f} | {t['pack_sync']['ns']/1e6:.3f} | {t['store_close']['ns']/1e6:.3f} |")
lines+=['','All 120 tail observations per host are exported in [Windows phases](windows-tail-diagnostics.json) and [WSL phases](wsl-tail-diagnostics.json), independently bound to raw receipts. This diagnostic does not waive the 25 ms gate.','']
lines+=['','## Nested phase diagnostics and timer overhead','',
'Path validation includes standalone requested-key checks as well as canonical leaf validation. Leaf encoding also occurs outside decode during edits. Intervals overlap; do not sum them or treat phase ratios as exclusive partitions.','',
'| Host | Operation | Variant | Native ms | Path ms | Canonical ms | Entry decode ms | Ref decode ms |','|---|---|---|---:|---:|---:|---:|---:|']
for h in hosts:
 for action in ['edit','lookup']:
  for v in ['n10p','n11p']:
   g=find(h,'matrix',v,action);lines.append(f"| {h} | {action} | {v} | {metric(g):.3f} | {metric(g,'phase_path_validation_ms'):.3f} | {metric(g,'phase_decode_canonical_ms'):.3f} | {metric(g,'phase_decode_entries_ms'):.3f} | {metric(g,'phase_decode_refs_ms'):.3f} |")
lines+=['','| Host | Operation | n10p/n10a median ratio | n11p/n11a median ratio |','|---|---|---:|---:|']
for h in hosts:
 for action in ['edit','lookup']:
  ratios=[metric(find(h,'matrix',v+'p',action))/metric(find(h,'matrix',v+'a',action)) for v in ['n10','n11']]
  lines.append(f"| {h} | {action} | {ratios[0]:.3f} | {ratios[1]:.3f} |")
lines+=['','## Complete matrix','',
'All 80 matrix aggregates are below. Raw metric arrays, CPU, process wall time, allocations, record/pack growth, structural counters and every phase are in the host summaries and archives.','',
'| Host | Variant | Shape / count | Operation / k | Native median / p95 ms | Max RSS MiB |','|---|---|---|---|---:|---:|']
for h,v in hosts.items():
 for g in v['groups']:
  if g['study']=='matrix':lines.append(f"| {h} | {g['version']} | {g['group']} / {g['count']} | {g['action']} / {g['k']} | {metric(g):.3f} / {metric(g,part='p95'):.3f} | {metric(g,'rss_mib','max'):.3f} |")
lines+=['','## Validation and provenance','',
'- 640 new timings: 400 matrix and 240 unprofiled tail observations, serial hosts with no builds/heavy I/O overlap.',
'- 340 new full-suite cases (85 per new variant per host), plus 340 reused immutable n10 control cases; 306 native calls per qualification campaign.',
'- 160 additional decoder cases: 20 per variant per host, 14 malformed and 6 valid boundary cases per set; valid content hashes ensure the codec is actually exercised.',
'- Per host: 227073 differential transitions (145103 accepted), plus 2046 ladder entries; exact old/new Result and error text agree.',
'- Deep ladder component checks: 1048575 -> 3069 (about 342x fewer), measured by separate native counters, not inferred from wall time.',
'- 40 full performance-tree audits: four immutable seeds and sixteen final trees per host, independently checked against the unchanged Python oracle and native semantic scans.',
'- All variants/hosts have identical result roots, semantic digests and structural counters; lookup leaves inventory unchanged; edit preserves old snapshots and publishes generation 2 atomically.',
'- Held-reader/GC/relocation, valid-hash corruption, quota and process-fault tests remain in the full qualification. Physical power loss is not covered.',
'- The first archive-verifier attempt exposed an overly specific harness expectation: a 4097-byte stored path is rejected earlier by the unchanged decoder front-code bound, not by path_valid. Archived errors agreed across all variants. The verifier expectation was corrected to that exact earlier-layer error; native code, campaigns and archives were unchanged. The failed verifier receipt is retained. The action journal also retains a no-match AGENTS search and a rejected report-patch context.',
f"- Independent archive verifier completed {audit['checks']} checks, binding build source/flags/binary hashes, campaign receipts, rows, every sample and recomputed aggregate. Native compilations, differential probes, qualifications and performance campaigns passed on their first attempts.",
'','| Host | Archive bytes | Archive SHA-256 |','|---|---:|---|']
for h in hosts:
 m=json.loads((HERE/'evidence'/f'{h}-manifest.json').read_text());lines.append(f"| {h} | {m['archive_bytes']} | {m['archive_sha256']} |")
lines+=['','[Windows manifest](evidence/windows-manifest.json), [Windows evidence](evidence/windows.zip), [WSL manifest](evidence/wsl-manifest.json), [WSL evidence](evidence/wsl.zip). Physical CAS/database files and native binaries remain on SSD; immutable source and binary hashes are retained for replay.','',
'## Limits and next step','',
'These are warm-host namespace operations: copy/fsync and verification are outside native timing, Store close is inside, and OS process wall time includes launch. Results do not establish device-cold behavior or end-to-end build/Bazel speedups. Five-sample controls do not establish tight confidence bounds; 30-sample p95 is an empirical order statistic. Shared prefixes receive the largest benefit; flat paths still need full validation.','',
'The next bounded experiment is the broad common-format comparison of retained n6a and the complete n11a candidate, including the earlier depth/cardinality and 10M-entry corpus. Do not select the general format from the narrower four-shape matrix here. Full namespace parent/traversal/BUILD/overlay semantics, source provenance/cooperating ingress, capability matrix, native Mac/ARM and the separate G2-G4 obligations remain open.','']
(HERE/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8',newline='\n')
print(json.dumps(dict(decision=summary['decision'],gates=gates,comparisons=[dict(host=c['host'],action=c['action'],speedup=c['speedup']) for c in comparisons])))
