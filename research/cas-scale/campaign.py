"""One host at a time: actual CAS256 inventory growth and sparse demand."""
import argparse,statistics
from common_scale import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--corpus',required=True);a=p.parse_args();base=Path(a.root);corpus=Path(a.corpus)
for part in ['proof','composition']:assert json.loads((base/f'cas-scale-{a.host}-{part}-sc2'/'summary.json').read_text())['status']=='pass'
c=Scale(a.root,'sc2',f'cas-scale-{a.host}-campaign-sc2',a.host);path=c.out/'store';samples=[];stages=[]
c.call(path,'init',quota=256<<30);save(c.out/'corpus-manifest.json',json.loads((corpus/'corpus.json').read_text()))
def tagged(action,phase,inventory,**kw):
    value=c.call(path,action,**kw);row=c.rows[-1];row.update(phase=phase,inventory=inventory);samples.append(row);save(c.out/'observations.json',samples);return value['result']
previous_n=0;previous_size=0
for inventory in [1000000,10000000,100000000]:
    free=shutil.disk_usage(base).free;estimate=200*inventory if not previous_n else math.ceil(previous_size/previous_n*(inventory-previous_n)*1.25)
    assert free>estimate+(5<<30),dict(free=free,estimated_growth=estimate)
    seed=c.call(path,'scale-seed',corpus=str(corpus),count=inventory)['result'];assert seed['inventory']==inventory
    counts=c.call(path,'scale-count')['result'];assert counts['counts']['cas_records']==inventory+(7 if previous_n else 0)
    size=sum(p.stat().st_size for p in path.iterdir() if p.is_file());stages.append(dict(inventory=inventory,seed=seed,counts=counts,actual_file_bytes=size,free_before=free,estimated_growth=estimate));save(c.out/'stages.json',stages);previous_n=inventory;previous_size=size
    contexts={n:c.seal(path,'chain',n) for n in [1000,10000]}
    for n,o in contexts.items():
        # A previous stage can retain the result; force one warm miss in all cases.
        if inventory>1000000:c.call(path,'unbind',context=o['context'])
        for action in ['build','exact']:tagged(action,'warmup',inventory,context=o['context'],count=n,requests=1,quantum=1024)
    for block in range(3):
        for n,o in contexts.items():
            for requests in ([1,64] if block%2==0 else [64,1]):
                c.call(path,'unbind',context=o['context'])
                for action in ['build','exact']:
                    v=tagged(action,'measure',inventory,context=o['context'],count=n,requests=requests,quantum=1024,block=block);assert v['root']==o['root'] and v['value']==o['value'] and v['hit']==(action=='exact')
                    if action=='exact':assert v['evaluator_entered'] is False and set(v['sql_access'])=={'cas_records','cas_bindings'}
                    else:assert v['eval']['executed']==n and len(v['eval']['roots'])==requests
        query=c.out/f'queries-{inventory}-{block}.bin';o=queries(corpus,inventory,100000,1009+block,query);save(query.with_suffix('.json'),o)
        for phase in ['read-warmup','read-measure']:verify_read(tagged('scale-read',phase,inventory,queries=str(query),block=block),o)
    print('completed actual inventory',inventory,flush=True)
growth=[]
for n in [1000,10000]:
    for requests in [1,64]:
        for action in ['build','exact']:
            peaks={size:max(r['os_peak_rss_bytes_at_completion'] for r in samples if r['phase']=='measure' and r['inventory']==size and r['config']['count']==n and r['config']['requests']==requests and r['config']['action']==action) for size in [1000000,100000000]};ratio=peaks[100000000]/peaks[1000000];growth.append(dict(count=n,requests=requests,action=action,peaks=peaks,ratio=ratio,pass_growth=ratio<=1.1))
summary=dict(status='pass',numerical_gate=all(r['pass_growth'] for r in growth),host=a.host,version='sc2',growth=growth,measurements=sum(r['phase']=='measure' for r in samples),full_read_measurements=sum(r['phase']=='read-measure' for r in samples),calls=len(c.rows));save(c.out/'summary.json',summary);print(json.dumps(summary))
