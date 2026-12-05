"""Finite preregistered fairness diagnostic and dense DAG oracle."""
import argparse,json,math,shutil
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--proof-only',action='store_true');a=p.parse_args()
base=Path(a.root);out=base/('p05-fairness-proof-v8' if a.proof_only else 'p05-fairness-scale-v8');out.mkdir(exist_ok=False)
for path in [Path(__file__),Path(__file__).with_name('P05-FAIRNESS-PROTOCOL.md')]:shutil.copy2(path,out/path.name)
build=json.loads((base/'build-v8/build.json').read_text());r=Runner(build['binary']['path'],out/'native');rows=[]
def call(name,**kw):
    cfg=dict(op='eval',path=str(out/(name+'.db')),budget_mib=256,**kw);row=r.call(cfg);v=row['value']['result'];assert v['remaining_waits']==0
    if 'tiny_at' in cfg:
        assert len([root for root in v['roots'] if root['request']>=1000 and root['value']==17 and root['state']==2])==10
        assert all(isinstance(n,int) and n>0 for n in v['tiny_latencies_ns'])
        row['tiny_p95_ns']=sorted(v['tiny_latencies_ns'])[math.ceil(.95*10)-1]
    rows.append({'name':name,'config':cfg,**row})
    with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'name':name,'wall_ns':v['wall_ns'],'tiny_p95_ns':row.get('tiny_p95_ns'),'executed':v['executed']})+'\n')
    return v
if a.proof_only:
    for shape,kw,expected,executed in [('bipartite',dict(count=10,width=7),280,18),('diamonds',dict(count=100),500,401)]:
        for ram in [False,True]:
            v=call(f'{shape}-{ram}',shape=shape,ram=ram,requests=64,**kw);assert v['expected']==expected and v['executed']==executed
    for policy in ['fifo','reserved']:
        for shape in ['chain','hot']:
            for isolated in [False,True]:
                call(f'{shape}-{policy}-{isolated}',shape=shape,count=1000,tiny_at=0 if isolated else 100,tiny_only=isolated,scheduler=policy)
else:
    assert json.loads((base/'p05-fairness-proof-v8/result.json').read_text())['binary']==build['binary']
    assert json.loads((base/'p05-correctness-v8/result.json').read_text())['binary']==build['binary']
    for block in range(5):
        call(f'{block}-isolated',shape='chain',count=1,tiny_at=0,tiny_only=True)
        for shape,event in [('chain',100000),('hot',2000100)]:
            for policy in (['fifo','reserved'] if block%2==0 else ['reserved','fifo']):
                call(f'{block}-{shape}-{policy}',shape=shape,count=1000000,tiny_at=event,scheduler=policy)
    v=call('bipartite-10m-edges',shape='bipartite',count=10000,width=1000,requests=64);assert v['expected']==5005000000 and v['executed']==11001
    v=call('diamonds-100k',shape='diamonds',count=100000,requests=64);assert v['expected']==500000 and v['executed']==400001
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'binary':build['binary'],'rows':rows},indent=2),encoding='utf-8');print(json.dumps({'status':'pass','host':a.host,'rows':len(rows)}))
