"""Conservative full-request upper bound for cancel-to-resource-release latency."""
import argparse,json,math,sys
from pathlib import Path
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE.parent/'composition'))
from common import Campaign,save,MiB
sys.path.insert(0,str(HERE.resolve()))
from proof import oracle,budget_check
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();c=Campaign(a.root,'b4',f'budget-{a.host}-cancel-b4',a.host);c.monitor=False;data=[]
path=c.out/'store';c.call(path,'init',quota=128*MiB,ram_mib=64)
source=c.out/'source';source.write_bytes(b'7\n')
for shape in ['io','hot-io']:c.call(path,'seal',source=str(source),shape=shape,count=7,ram_mib=64)
source.unlink()
for block in range(25):
    for shape in ['io','hot-io']:
        for workers in [1,4,8,16]:
            for requests in [1,2,4,16,64]:
                o=oracle(shape,7);v=c.call(path,'build',context=o['context'],workers=workers,requests=requests,ram_mib=64,io_delay_ms=(block%2)*2,cancel_at=2 if shape=='io' else 4,cancel_all=True)['result'];row=c.rows[-1];e=v['eval']
                assert v['hit'] is False and v['published'] is False and e['epoch_fenced'] and e['late_completion_rejected'];assert not any(r['active'] for r in e['roots']);budget_check(row['value']['memory_budget']['last_operation'],64*MiB);assert row['os_peak_rss_bytes_at_completion']<=64*MiB
                data.append(dict(block=block,shape=shape,workers=workers,requests=requests,id=row['id'],native_ns=row['value']['native_ns'],process_wall_ns=row['process_wall_ns'],rss=row['os_peak_rss_bytes_at_completion']))
    save(c.out/'observations.json',data);print('full-request cancel block',block,flush=True)
times=sorted(r['native_ns'] for r in data);p99=times[math.ceil(.99*len(times))-1];assert len(times)==1000 and p99<=10**9
save(c.out/'summary.json',dict(status='pass',samples=1000,p99_full_request_ns=p99,max_full_request_ns=max(times),scope='native entry through composition/resource teardown; includes pre-cancel work, conservative upper bound; excludes later response serialization/observer'))
print(json.dumps(json.loads((c.out/'summary.json').read_text())))
