"""Pure recomputation from raw receipts, never a new timing run."""
import argparse,json,math,statistics
from collections import defaultdict
from pathlib import Path
def distribution(values):
    values=sorted(values);assert values
    return dict(n=len(values),min=values[0],median=statistics.median(values),p95=values[math.ceil(.95*len(values))-1],max=values[-1])
def summarize(base,host):
    folder=base/f'namespace-{host}-n3-benchmark';rows=json.loads((folder/'rows.json').read_text());samples=json.loads((folder/'samples.json').read_text());complete=json.loads((folder/'complete.json').read_text());assert complete['status']=='pass' and complete['samples']==len(samples)==1441 and complete['calls']==len(rows)
    supplement=base/f'namespace-{host}-n3-matched';sr=json.loads((supplement/'rows.json').read_text());ss=json.loads((supplement/'samples.json').read_text());sc=json.loads((supplement/'complete.json').read_text());assert sc['status']=='pass' and sc['samples']==len(ss)==50 and sc['calls']==len(sr)
    for sample in ss:sample['row']+=len(rows)
    rows+=sr;samples+=ss
    isolated=base/f'namespace-{host}-n3-isolated';ir=json.loads((isolated/'rows.json').read_text());ii=json.loads((isolated/'samples.json').read_text());ic=json.loads((isolated/'complete.json').read_text());assert ic['status']=='pass' and ic['samples']==len(ii)==100 and ic['calls']==len(ir)
    for sample in ii:sample['row']+=len(rows)
    rows+=ir;samples+=ii
    groups=defaultdict(list)
    for sample in samples:
        row=rows[sample['row']];assert row['value']['status']=='pass' and sample['native_ns']==row['value']['native_ns'] and sample['rss']==row['os_peak_rss_bytes_at_completion'] and sample['result']==row['value']['result']['result'];assert sample['rss'] is not None
        stats=sample['result'].get('stats',{});assert stats.get('pending_bytes_peak',0)<=1<<20
        groups[(sample['count'],sample['group'])].append((sample,row))
    result=[]
    for (count,group),items in sorted(groups.items()):
        value=dict(count=count,group=group,native_ms=distribution([s['native_ns']/1e6 for s,r in items]),process_ms=distribution([r['process_wall_ns']/1e6 for s,r in items]),rss_mib=distribution([s['rss']/(1<<20) for s,r in items]),rust_peak_mib=distribution([r['value']['allocation']['rust_peak_bytes']/(1<<20) for s,r in items]),pack_read_bytes=distribution([r['value']['result']['pack_read_bytes'] for s,r in items]))
        cpu=[r['os_process_cpu_ns']/1e6 for s,r in items if r['os_process_cpu_ns'] is not None]
        if cpu:value['process_cpu_ms']=distribution(cpu)
        for field in ['page_reads','records_staged','encoded_bytes_staged','pending_bytes_peak','stack_peak']:
            value[field]=distribution([s['result'].get('stats',{}).get(field,0) for s,r in items])
        result.append(value)
    qual=base/f'namespace-{host}-n3-qualification';qr=json.loads((qual/'rows.json').read_text());depth=[]
    for i,r in enumerate(qr):
        if r['config']['action']=='seed' and 'depth' in r['config']:
            edit=qr[i+1];depth.append(dict(depth=r['config']['depth'],seed_ms=r['value']['native_ns']/1e6,edit_ms=edit['value']['native_ns']/1e6,rss_mib=edit['os_peak_rss_bytes_at_completion']/(1<<20),stats=edit['value']['result']['result']['stats']))
    return dict(host=host,version='n3',binary_sha256=json.loads((base/'build-n3/build.json').read_text())['binary']['sha256'],qualification=json.loads((qual/'complete.json').read_text()),samples=len(samples),calls=len(rows),groups=result,depth=depth,checks=json.loads((folder/'checks.json').read_text())+json.loads((supplement/'checks.json').read_text()),isolated_retention=json.loads((isolated/'retention.json').read_text()),measurement_scope='warm OS cache, fresh processes, serial hosts; native and process wall; ACK peak RSS; no child sampler; Rust requested bytes exclude native allocations; page_reads includes pending page accesses')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);v=summarize(base,a.host);target=base/f'namespace-{a.host}-summary.json';target.write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(path=str(target),groups=len(v['groups']),samples=v['samples'],calls=v['calls'])))
