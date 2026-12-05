"""Frozen v2 scale/lifecycle campaign; original receipts live beside SSD data."""
import argparse,hashlib,json,os,shutil,time
from pathlib import Path
from runner import Runner
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root).resolve();out=base/'scale-v2';out.mkdir(exist_ok=False)
build=json.loads((base/'build-v2/build.json').read_text());correct=json.loads((base/'correctness-v2/result.json').read_text());assert build['binary']==correct['binary'] and correct['status']=='pass'
assert hashlib.sha256(Path(build['binary']['path']).read_bytes()).hexdigest()==build['binary']['sha256']
for path in [HERE/'P03-SCALE-PROTOCOL.md',Path(__file__),HERE/'runner.py']:shutil.copy2(path,out/path.name)
r=Runner(build['binary']['path'],out/'native');rows=[]
def call(kind,path,op,**kwargs):
    config=dict(backend=kind,path=str(path),op=op,**kwargs)
    r.log({'kind':'stage','config':config,'free_bytes':shutil.disk_usage(base).free})
    assert shutil.disk_usage(base).free>30<<30,'capacity reserve'
    row=r.call(config);rows.append({'config':config,**row})
    with (out/'progress.jsonl').open('a',encoding='utf-8')as f:f.write(json.dumps({'backend':kind,'op':op,'config':kwargs,'wall_ns':row['value']['result']['wall_ns'],'rss':row['os_peak_rss_bytes_at_completion']})+'\n')
    return row
order=['sqlite','rocks'] if a.host=='windows' else ['rocks','sqlite']
for kind in order:
    path=out/f'{kind}-inventory';previous=0
    for inventory in [1_000_000,10_000_000,100_000_000]:
        call(kind,path,'ingest',start=previous,count=inventory-previous,batch=4096);previous=inventory
        for block in range(3):
            for distribution in ['uniform','sequential','hot80','hot99']:
                for op in (['read','index-read'] if block%2==0 else ['index-read','read']):
                    call(kind,path,op,count=20000,inventory=inventory,distribution=distribution,seed=42+block)
        call(kind,path,'cursor',count=100000,batch=128)
    for budget in [32,96]:
        for block in range(3):call(kind,path,'read',count=20000,inventory=100_000_000,budget_mib=budget,seed=42+block)
    path=out/f'{kind}-lifecycle'
    call(kind,path,'ingest',count=100000,batch=1024,sizes='mixed')
    call(kind,path,'read',count=100000,inventory=100000,distribution='sequential',sizes='mixed')
    call(kind,path,'ingest',count=100000,batch=1024,sizes='mixed',version=1)
    call(kind,path,'read',count=100000,inventory=100000,distribution='sequential',sizes='mixed',version=1)
    call(kind,path,'cursor',count=100000,batch=128)
    for fanout in [1,4,16,128,1000]:call(kind,path,'waits',count=100,fanout=fanout)
    call(kind,path,'delete',start=50000,count=50000)
    call(kind,path,'relocate');call(kind,path,'gc');call(kind,path,'compact')
    call(kind,path,'read',count=50000,inventory=50000,distribution='sequential',sizes='mixed',version=1)
result={'status':'pass','host':a.host,'build':build,'correctness':correct,'rows':rows,'protocol_sha256':hashlib.sha256((out/'P03-SCALE-PROTOCOL.md').read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({'host':a.host,'rows':len(rows),'status':'pass'}))
