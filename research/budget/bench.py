"""Frozen five-block, same-binary admission control; serial hosts only."""
import argparse,json,statistics,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'composition'))
from common import Campaign,save,MiB
sys.path.insert(0,str(HERE.resolve()))
from proof import oracle,budget_check
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root)
for part in ['proof','composition','cancel']:assert json.loads((base/f'budget-{a.host}-{part}-{a.version}'/'summary.json').read_text())['status']=='pass'
c=Campaign(a.root,a.version,a.name,a.host);c.monitor=False;observations=[];fixtures={}
def call(path,action,*,phase,block=-1,**kw):
    value=c.call(path,action,**kw);row=c.rows[-1];row.update(phase=phase,block=block);save(c.out/'rows.json',c.rows)
    if phase in ['warmup','measure']:
        observations.append(row);save(c.out/'observations.json',observations)
        result=value['result'];o=oracle('chain',row['config']['count']);assert result['value']==o['value'] and result['root']==o['root'];assert result['hit']==(action=='exact')
        if action=='exact':assert result['evaluator_entered'] is False and set(result['sql_access'])=={'cas_records','cas_bindings'}
        if kw['budget_mode']=='enforce':budget_check(row['value']['memory_budget']['last_operation'],kw['ram_mib']*MiB)
        assert row['os_peak_rss_bytes_at_completion']<=kw['ram_mib']*MiB
    return value
# One untimed miss+exact warmup per arm/profile/demand; all receipts retained.
for mib in [64,128,256,512]:
    for n in [1000,10000]:
        for mode in ['enforce','observe']:
            path=c.out/f'{mib}-{n}-{mode}';kw=dict(ram_mib=mib,budget_mode=mode,count=n);o=oracle('chain',n);fixtures[mib,n,mode]=(path,kw,o)
            call(path,'init',phase='setup',quota=128*MiB,**kw);source=c.out/'source';source.write_bytes(b'7\n');call(path,'seal',phase='setup',shape='chain',source=str(source),**kw);source.unlink()
            call(path,'build',phase='warmup',context=o['context'],**kw);call(path,'exact',phase='warmup',context=o['context'],**kw)
for block in range(5):
    for i,mib in enumerate([64,128,256,512]):
        for j,n in enumerate([1000,10000]):
            modes=['enforce','observe'] if (block+i+j)%2==0 else ['observe','enforce']
            for action in ['exact','build']:
                for mode in modes:
                    path,kw,o=fixtures[mib,n,mode]
                    if action=='build':call(path,'unbind',phase='preparation',context=o['context'],**kw)
                    call(path,action,phase='measure',block=block,context=o['context'],**kw)
    print('block',block,'complete',flush=True)
assert len(observations)==192 and sum(x['phase']=='measure' for x in observations)==160
save(c.out/'summary.json',dict(status='pass',host=a.host,version=a.version,measurements=160,warmups=32,calls=len(c.rows)))
print('pass: 160 measurements, 32 warmups')
