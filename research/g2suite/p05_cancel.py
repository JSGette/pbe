"""Predeclared v5 cancellation repair measurement, preserving v4 failures."""
import argparse,json,shutil
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/'p05-cancel-v5';out.mkdir(exist_ok=False);build=json.loads((base/'build-v5/build.json').read_text());proof=json.loads((base/'p05-correctness-v5/result.json').read_text());assert build['binary']==proof['binary']
shutil.copy2(__file__,out/'p05_cancel.py');r=Runner(build['binary']['path'],out/'native');rows=[]
# Five repeats, same 1M definitions / 64 subscribers. A late hot-child cancel
# is intentionally more severe than the 100k-event reproduction.
for block in range(5):
    for shape,event in [('chain',100000),('hot',100000),('hot',1900000)]:
        cfg=dict(op='eval',path=str(out/f'{shape}-{event}-{block}.db'),shape=shape,count=1000000,requests=64,cancel_at=event,cancel_all=True)
        row=r.call(cfg);v=row['value']['result'];assert v['admitted_after_cancel']==0 and v['executed_after_cancel']==0 and v['remaining_waits']==0
        rows.append({'config':cfg,**row})
        with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'shape':shape,'event':event,'block':block,'cancellation_ns':v['cancellation_ns']})+'\n')
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'build':build,'rows':rows},indent=2),encoding='utf-8');print(json.dumps({'host':a.host,'rows':len(rows),'status':'pass'}))
