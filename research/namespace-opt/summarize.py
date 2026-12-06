import argparse,json,statistics
from collections import defaultdict
from pathlib import Path
from optcommon import save
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'namespace-opt-{a.host}-comparison';complete=json.loads((out/'complete.json').read_text());assert complete['samples']==240
assert json.loads((out/'catalog-complete.json').read_text())['catalogues']==9
samples=json.loads((out/'samples.json').read_text());rows={v:json.loads((base/f'namespace-opt-{a.host}-{v}-benchmark/rows.json').read_text()) for v in ['n3','n4','n5']}
groups=defaultdict(list)
for s in samples:groups[s['version'],s['group'],s['count'],s['k']].append(s)
result=[]
for (v,g,n,k),ss in sorted(groups.items()):
    assert len(ss)==5 and {s['block'] for s in ss}==set(range(5))
    rr=[rows[v][s['row']] for s in ss];assert all(r['value']['result']['result']==s['result'] for s,r in zip(ss,rr))
    values=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss])
    for metric in ss[0]['result']['stats']:values[metric]=[s['result']['stats'][metric] for s in ss]
    result.append(dict(version=v,group=g,count=n,k=k,samples=5,metrics={key:dict(min=min(vs),median=statistics.median(vs),p95=max(vs),max=max(vs),values=vs) for key,vs in values.items()},snapshot=ss[0]['result']['snapshot']))
qual={v:json.loads((base/f'namespace-opt-{a.host}-{v}-qualification/complete.json').read_text()) for v in ['n4','n5']}
value=dict(host=a.host,status='pass',samples=len(samples),qualification=qual,groups=result,catalogues=json.loads((out/'catalog-audit.json').read_text()),seeds=json.loads((out/'seeds.json').read_text()),binary_hashes={v:json.loads((base/f'build-{v}/build.json').read_text())['binary']['sha256'] for v in ['n3','n4','n5']})
save(out/'summary.json',value);save(Path(__file__).parent/(a.host+'-summary.json'),value)
print(json.dumps(dict(host=a.host,groups=len(result),samples=len(samples),qualification=qual)))
