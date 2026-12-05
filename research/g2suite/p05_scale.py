"""Frozen native sparse/deep/wide evaluator matrix with disk state."""
import argparse,hashlib,json,shutil
from pathlib import Path
from runner import Runner
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--name',default='p05-scale-v4');a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False)
build=json.loads((base/'build-v4/build.json').read_text());proof=json.loads((base/'p05-oracles-10k-v4/result.json').read_text());assert build['binary']==proof['binary'] and proof['status']=='pass' and proof['seeds']==10000
for path in [Path(__file__),HERE/'P05-SCALE-PROTOCOL.md',HERE/'runner.py']:shutil.copy2(path,out/path.name)
if a.name.endswith('-recheck'):shutil.copy2(HERE/'P05-RECHECK-PROTOCOL.md',out/'P05-RECHECK-PROTOCOL.md')
r=Runner(build['binary']['path'],out/'native');rows=[];serial=0
def call(name,**kw):
    global serial
    serial+=1;config={'op':'eval','path':str(out/f'{serial:03}-{name}.db'),**kw}
    r.log({'kind':'stage','name':name,'config':config});row=r.call(config);rows.append({'name':name,'config':config,**row})
    with (out/'progress.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps({'name':name,'config':config,'rss':row['os_peak_rss_bytes_at_completion'],'result':row['value']['result']})+'\n')
    return row
graph=out/'inventory.db';previous=0
for inventory in [1_000_000,10_000_000,100_000_000]:
    call(f'seed-{inventory}',op='seed-eval-inventory',path=str(graph),start=previous,count=inventory-previous);previous=inventory
    for block in range(3):
        for count in [1000,10000]:
            for requests in [1,64]:call(f'sparse-{inventory}-{count}-{requests}-{block}',graph=str(graph),shape='chain',count=count,requests=requests)
for shape in ['chain','fanin','fanout','stream','hot']:call(f'million-{shape}',shape=shape,count=1_000_000)
for count in [2,100000]:call(f'cycle-{count}',shape='cycle',count=count)
for cap in [64,128,256,512]:
    for requests in [1,2,4,16,64]:
        for shape in ['chain','fanin','hot']:call(f'window-{cap}-{requests}-{shape}',shape=shape,count=10000,requests=requests,budget_mib=cap)
for shape in ['chain','fanin','hot']:
    for ram in [False,True]:call(f'control-{shape}-{ram}',shape=shape,count=100000,ram=ram)
for shape in ['chain','hot']:
    for all_ in [False,True]:call(f'cancel-{shape}-{all_}',shape=shape,count=100000,requests=64,cancel_at=10000,cancel_all=all_)
call('cancel-million-chain',shape='chain',count=1_000_000,requests=64,cancel_at=100000,cancel_all=True)
result={'status':'pass','host':a.host,'build':build,'proof':{'binary':proof['binary'],'seeds':proof['seeds'],'count':proof['count']},'rows':rows,'protocol_sha256':hashlib.sha256((out/'P05-SCALE-PROTOCOL.md').read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({'status':'pass','host':a.host,'rows':len(rows)}))
