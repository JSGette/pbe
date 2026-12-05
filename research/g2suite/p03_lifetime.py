"""Cross-process pack ownership and bounded submitter correctness."""
import argparse,json,os,subprocess
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'p03-lifetime-{a.version}';out.mkdir(exist_ok=False);(out/'p03_lifetime.py').write_bytes(Path(__file__).read_bytes())
build=json.loads((base/f'build-{a.version}/build.json').read_text());r=Runner(build['binary']['path'],out/'native');cases=[]
def call(kind,path,op,**kwargs):return r.call(dict(backend=kind,path=str(path),op=op,**kwargs),env={'PBE_ROCKS_BLOOM':'1'})
for kind in ['sqlite','rocks']:
    for death in [False,True]:
        path=out/f'{kind}-{death}';call(kind,path,'ingest',count=513,batch=128)
        holders=[]
        for i in range(2):
            argv=[build['binary']['path'],json.dumps(dict(op='pin-file',path=str(path)))];r.log({'kind':'pin_start','argv':argv})
            proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);event=json.loads(r.line(proc));assert event['event']=='pin-held';holders.append(proc);r.log({'kind':'pin_held','pid':proc.pid,'event':event})
        call(kind,path,'relocate');assert call(kind,path,'gc')['value']['result']['details']['pinned']
        for i,proc in enumerate(holders):
            if death:proc.kill();proc.wait(timeout=10);r.log({'kind':'pin_killed','pid':proc.pid,'exit_code':proc.returncode})
            else:
                proc.stdin.write(b'\n');proc.stdin.flush();result=json.loads(proc.stdout.readline());proc.wait(timeout=10);assert result['status']=='pass' and result['result']['pinned_bytes_unchanged'];r.log({'kind':'pin_released','pid':proc.pid,'value':result})
            gc=call(kind,path,'gc')['value']['result']['details'];assert gc['pinned']==(i==0)
            if i==1:assert gc['removed']==1
        call(kind,path,'read',count=513,inventory=513,distribution='sequential');cases.append({'backend':kind,'case':'two-pins-death' if death else 'two-pins-close','pass':True})
    for submitters in [1,4,16,64]:
        for pct in [5,50]:
            path=out/f'{kind}-{submitters}-{pct}';call(kind,path,'ingest',count=10000,batch=1024)
            row=call(kind,path,'submitters',count=1000,inventory=10000,submitters=submitters,write_pct=pct)
            v=row['value']['result']['details'];assert v['writes']==pct*10 and v['reads']==1000-pct*10
            cases.append({'backend':kind,'case':f'submitters-{submitters}-{pct}','pass':True})
(out/'result.json').write_text(json.dumps({'status':'pass','binary':build['binary'],'cases':cases,'count':len(cases)},indent=2),encoding='utf-8');print(json.dumps({'status':'pass','cases':len(cases)}))
