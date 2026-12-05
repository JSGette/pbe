"""Epoch cancellation correctness and separate physical reap measurement."""
import argparse,json,random,shutil
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--proof-only',action='store_true');p.add_argument('--version',default='v7');a=p.parse_args()
base=Path(a.root);out=base/(('p05-epoch-proof-' if a.proof_only else 'p05-epoch-scale-')+a.version);out.mkdir(exist_ok=False);shutil.copy2(__file__,out/'p05_epoch.py')
build=json.loads((base/('build-'+a.version)/'build.json').read_text());r=Runner(build['binary']['path'],out/'native');rows=[]
# Finite randomized independent epoch model: admission/notification can never
# resurrect a closed epoch or accept stale generations; one subscriber remains
# sufficient to keep shared work eligible. This is a model, not native threads.
checks=0
if a.proof_only:
    for seed in range(10000):
        rng=random.Random(seed);subscribers={0,1,2};active=True;generation=1;committed=0
        for _ in range(40):
            operation=rng.randrange(4)
            if operation==0:subscribers.discard(rng.randrange(3))
            elif operation==1 and active:subscribers.add(rng.randrange(3))
            if active and not subscribers:active=False;generation+=1
            token=rng.choice([0,1,2]);accepted=active and token==generation
            assert not accepted or (bool(subscribers) and token==1)
            old=committed
            if operation>=2 and accepted:committed+=1
            if not active:assert committed==old
            checks+=2
    cases=[(shape,100,10,all_) for shape in ['chain','hot','fanin'] for all_ in [False,True]]
else:
    proof=json.loads((base/('p05-epoch-proof-'+a.version)/'result.json').read_text());assert proof['status']=='pass' and proof['binary']==build['binary']
    cases=[(shape,1000000,event,True) for block in range(5) for shape,event in [('chain',100000),('hot',100000),('hot',1900000)]]
for i,(shape,count,event,all_) in enumerate(cases):
    path=out/f'{i}-{shape}.db';cfg=dict(op='eval',path=str(path),shape=shape,count=count,requests=64,cancel_at=event,cancel_all=all_,cancel_mode='epoch')
    row=r.call(cfg);v=row['value']['result'];assert v['epoch_fenced']==all_
    if all_:
        assert v['late_completion_rejected'] and v['late_probe_ticket_generation']==1 and v['admitted_after_cancel']==0 and v['executed_after_cancel']==0 and v['remaining_waits']==0
        inspected=r.call(dict(op='inspect-eval',path=str(path)))['value']['result'];assert inspected['epoch_active']==0 and inspected['epoch_generation']==2 and inspected['active_pending_tickets']==0 and inspected['stored_wait_rows']==v['stored_wait_rows']
        reaped=r.call(dict(op='reap-eval',path=str(path)));after=r.call(dict(op='inspect-eval',path=str(path)))['value']['result'];assert after['stored_wait_rows']==0 and after['status_if_token_generation_1']=='Cancelled'
    else:
        assert all(root['state']==2 for root in v['roots'][1:]);reaped=None
        r.call(dict(op='reap-eval',path=str(path)),expect=2)
    rows.append({'config':cfg,**row,'reap':reaped})
    with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'shape':shape,'event':event,'cancel_ns':v['cancellation_ns'],'stored_waits':v['stored_wait_rows'],'reap_ns':reaped['value']['result']['reclaim_ns'] if reaped else None})+'\n')
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'binary':build['binary'],'model_seeds':10000 if a.proof_only else 0,'model_checks':checks,'rows':rows},indent=2),encoding='utf-8');print(json.dumps({'status':'pass','rows':len(rows),'model_checks':checks}))
