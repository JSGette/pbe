import argparse,json,math,statistics
from collections import defaultdict
from pathlib import Path
from formatcommon import save
def aggregate(v):return dict(min=min(v),median=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v),values=v)
def metrics(ss,rr):
    values=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss],ref_page_reads=[s['result']['stats'].get('ref_page_reads',0) for s in ss])
    for metric in ss[0]['result']['stats']:values[metric]=[s['result']['stats'][metric] for s in ss]
    for phase in ss[0]['phase_trace']:values['phase_'+phase+'_ms']=[s['phase_trace'][phase]['ns']/1e6 for s in ss]
    return {k:aggregate(v) for k,v in values.items()}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=base/f'namespace-format-{a.host}-comparison';versions=['n6a','n11a']
    assert json.loads((out/'complete.json').read_text())['samples']==400
    samples=json.loads((out/'samples.json').read_text());rows={v:json.loads((base/f'namespace-format-{a.host}-{v}-benchmark/rows.json').read_text()) for v in versions};groups=defaultdict(list);seeds=json.loads((out/'seeds.json').read_text())
    for s in samples:groups[s['study'],s['action'],s['version'],s['group'],s['count'],s['k']].append(s)
    result=[]
    for (study,action,v,g,n,k),ss in sorted(groups.items()):
        count=30 if study=='tail' else 5;assert len(ss)==count and {s['block'] for s in ss}==set(range(count));rr=[rows[v][s['row']] for s in ss]
        assert all(r['value']['result']['result']==s['result'] for s,r in zip(ss,rr))
        result.append(dict(study=study,action=action,version=v,group=g,count=n,k=k,samples=count,metrics=metrics(ss,rr),snapshot=ss[0]['result']['snapshot'] if action=='edit' else seeds[f'{v}-{g}-{n}']['snapshot']))
    qual={v:json.loads((base/f"{'namespace-refs' if v=='n6a' else 'namespace-prefix'}-{a.host}-{v}-qualification/complete.json").read_text()) for v in versions}
    value=dict(host=a.host,status='pass',samples=len(samples),qualification=qual,groups=result,seeds=seeds,checks=json.loads((out/'checks.json').read_text()),format_probe=json.loads((out/'format-probe.json').read_text()),tail_samples=[s for s in samples if s['study']=='tail'],binary_hashes={v:json.loads((base/f'build-{v}/build.json').read_text())['binary']['sha256'] for v in versions})
    save(out/'summary.json',value);save(Path(__file__).parent/(a.host+'-summary.json'),value);print(json.dumps(dict(host=a.host,groups=len(result),samples=len(samples),qualification=qual)))
if __name__=='__main__':main()
