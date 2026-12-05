"""Typed interpreter oracle/cancellation corpus; deterministic random DAGs."""
import argparse,hashlib,json,random
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--seeds',type=int,default=200);a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False);build=json.loads((base/f'build-{a.version}/build.json').read_text());r=Runner(build['binary']['path'],out/'native');cases=[]
(out/'p05_correctness.py').write_bytes(Path(__file__).read_bytes())
def call(name,**kw):
    row=r.call(dict(op='eval',path=str(out/(name+'.db')),**kw));v=row['value']['result'];assert v['remaining_waits']==0
    cases.append({'case':name,'events':v['events'],'tickets':v['tickets'],'executed':v['executed'],'roots':v['roots'],'cancellation_ns':v['cancellation_ns']})
    return v
for ram in [False,True]:
    for shape in ['chain','fanin','fanout','stream','hot','cycle','branch','failure','missing']:
        v=call(f'{shape}-{ram}',shape=shape,count=31,ram=ram,requests=4,quantum=7)
        if shape=='chain':assert v['executed']==31
        if shape in ['fanin','fanout','stream']:assert v['executed']==32
        if shape=='hot':assert v['executed']==33 and v['max_wait_rows']>=31
        if shape=='branch':assert v['executed']==3
    for shape in ['chain','fanin','hot']:
        for all_ in [False,True]:
            v=call(f'cancel-{shape}-{ram}-{all_}',shape=shape,count=31,ram=ram,requests=4,quantum=3,cancel_at=10,cancel_all=all_)
            assert v['cancelled'] and v['roots'][0]['active']==0
            assert all(x['active']==0 for x in v['roots']) if all_ else all(x['state']==2 for x in v['roots'][1:])
            if all_:assert v['admitted_after_cancel']==0 and v['executed_after_cancel']==0
for seed in range(a.seeds):
    if seed%250==0:r=Runner(build['binary']['path'],out/f'fuzz-{seed//250:04}')
    rng=random.Random(seed);n=rng.randrange(4,24);nodes=[];values={};demanded=set()
    for i in reversed(range(n)):
        op=rng.randrange(6) if i+2<n else 0
        if op==0:a1,b,n1=rng.randrange(1,20),0,0;value=a1
        elif op==1:a1,b,n1=rng.randrange(i+1,n),rng.randrange(4),0;value=None if values[a1] is None else values[a1]+b
        elif op in [2,4]:a1,b,n1=rng.randrange(i+1,n-1),0,2;vv=[values[j] for j in range(a1,a1+2)];value=None if None in vv else sum(vv)
        elif op==3:
            a1,b,n1=[rng.randrange(i+1,n) for _ in range(3)];value=None if values[a1] is None else values[b if values[a1]%2==0 else n1]
        else:a1,b,n1=0,0,0;value=None
        nodes.append([i,op,a1,b,n1]);values[i]=value
    v=call(f'fuzz-{seed}',nodes=nodes,expected=-1 if values[0] is None else values[0],ram=True,requests=rng.choice([1,2,4,16,64]),quantum=rng.choice([1,3,7,128]))
    for root in v['roots']:assert root['state']==(3 if values[0] is None else 2) and (values[0] is None or root['value']==values[0])
result={'status':'pass','binary':build['binary'],'seeds':a.seeds,'cases':cases,'count':len(cases),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({'status':'pass','count':len(cases),'seeds':a.seeds}))
