"""Five serial blocks, each exact sample owns a new process and reader guard."""
import argparse,statistics,math
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);c.monitor=False;fixtures=[];samples=[]
for unrelated,count,q in [(0,1000,128),(0,10000,128),(100000,1000,512),(100000,10000,512)]:
    name=f'u{unrelated}-n{count}-q{q}';path=c.out/name;c.call(path,'init',quota=q*MiB)
    if unrelated:c.call(path,'seed',count=unrelated)
    source=c.out/'source.txt';source.write_bytes(b'7\n');o=oracle('chain',count);v=c.call(path,'seal',source=str(source),count=count)['result'];source.unlink();assert v['context']==o['context']
    c.call(path,'build',context=o['context']);verify_catalog(path);fixtures.append((name,path,o))
save(c.out/'fixtures.json',[dict(name=name,oracle=o) for name,_,o in fixtures])
for block in range(5):
    # Rotate fixture order. Never run another host/build/copy during timing.
    for name,path,o in fixtures[block%4:]+fixtures[:block%4]:
        c.call(path,'unbind',context=o['context']);v=c.call(path,'build',context=o['context'])['result'];assert v['published'] and v['value']==o['value']
        row=c.rows[-1];samples.append(dict(block=block,fixture=name,mode='miss',row_id=row['id'],native_ns=row['value']['native_ns'],process_wall_ns=row['process_wall_ns'],rss=row['os_peak_rss_bytes_at_completion'],open_ns=row['value']['result']['open_ns'],lookup_ns=None))
        for repeat in range(20):
            v=c.call(path,'exact',context=o['context'])['result'];assert v['root']==o['root'] and v['value']==o['value'] and set(v['sql_access'])=={'cas_records','cas_bindings'} and not v['evaluator_entered']
            row=c.rows[-1];samples.append(dict(block=block,repeat=repeat,fixture=name,mode='exact',row_id=row['id'],native_ns=row['value']['native_ns'],process_wall_ns=row['process_wall_ns'],rss=row['os_peak_rss_bytes_at_completion'],open_ns=row['value']['result']['open_ns'],lookup_ns=v['lookup_ns']))
    save(c.out/'samples.json',samples);print('block',block+1,flush=True)
summary={}
for name,_,_ in fixtures:
    summary[name]={}
    for mode in ['exact','miss']:
        rows=[r for r in samples if r['fixture']==name and r['mode']==mode];values={}
        for metric in ['native_ns','process_wall_ns','rss','open_ns','lookup_ns']:
            v=sorted(r[metric] for r in rows if r[metric] is not None)
            if v:values[metric]=dict(median=statistics.median(v),p95=v[math.ceil(.95*len(v))-1],max=max(v))
        summary[name][mode]=dict(n=len(rows),metrics=values)
save(c.out/'summary.json',dict(status='pass',host=a.host,fixtures=summary,calls=len(c.rows),timing_scope='fresh process, cache uncontrolled; native includes open/close; process includes ACK observer; no Bazel ratio'))
