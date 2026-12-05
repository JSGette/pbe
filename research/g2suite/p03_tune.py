"""Frozen native tuned RocksDB and bounded-submitter lifecycle campaign."""
import argparse,hashlib,json,shutil,time
from pathlib import Path
from runner import Runner
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/'p03-tune-v6';out.mkdir(exist_ok=False);build=json.loads((base/'build-v6/build.json').read_text())
proof=json.loads((base/'p03-lifetime-v6/result.json').read_text());recovery=json.loads((base/'correctness-v6-bloom/result.json').read_text());assert build['binary']==proof['binary']==recovery['binary']
for path in [Path(__file__),HERE/'P03-TUNING-PROTOCOL.md',HERE/'runner.py']:shutil.copy2(path,out/path.name)
r=Runner(build['binary']['path'],out/'native');rows=[]
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(8<<20):h.update(chunk)
    return h.hexdigest()
source=base/'scale-v2/rocks-inventory';tuned=out/'rocks-inventory';t=time.monotonic();shutil.copytree(source,tuned);copied=time.monotonic()-t
manifest={}
for path in source.rglob('*'):
    if path.is_file():
        rel=path.relative_to(source);digest=sha(path);assert sha(tuned/rel)==digest;manifest[rel.as_posix()]={'bytes':path.stat().st_size,'sha256':digest}
(out/'copy.json').write_text(json.dumps({'seconds':copied,'source':str(source),'destination':str(tuned),'files':manifest},indent=2),encoding='utf-8')
def call(name,kind,path,op,**kw):
    cfg=dict(backend=kind,path=str(path),op=op,**kw);r.log({'kind':'stage','name':name,'config':cfg});row=r.call(cfg,env={'PBE_ROCKS_BLOOM':'1'});rows.append({'name':name,'config':cfg,**row})
    with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'name':name,'backend':kind,'op':op,'wall_ns':row['value']['result']['wall_ns'],'rss':row['os_peak_rss_bytes_at_completion']})+'\n')
    return row
before={p.name for p in (tuned/'index.rocks').glob('*.sst')};call('filter-rebuild','rocks',tuned,'compact');after={p.name for p in (tuned/'index.rocks').glob('*.sst')};assert before!=after
(out/'sst-rewrite.json').write_text(json.dumps({'before':sorted(before),'after':sorted(after)},indent=2),encoding='utf-8')
for block in range(3):
    for distribution in ['uniform','sequential','zipf08','zipf12']:
        for kind in (['sqlite','rocks'] if block%2==0 else ['rocks','sqlite']):
            path=base/'scale-v2/sqlite-inventory' if kind=='sqlite' else tuned
            for warmup in [True,False]:call(f'read-{block}-{distribution}-warmup-{warmup}',kind,path,'read',count=20000,inventory=100000000,distribution=distribution,seed=42+block)
for cap in [32,96,256]:
    for submitters in [1,4,16,64]:
        for pct in [5,50]:
            for block in range(3):
                for kind in (['sqlite','rocks'] if block%2==0 else ['rocks','sqlite']):
                    name=f'mix-{cap}-{submitters}-{pct}-{block}-{kind}';path=out/name
                    call(name+'-seed',kind,path,'ingest',count=10000,batch=1024,budget_mib=cap)
                    call(name,kind,path,'submitters',count=1000,inventory=10000,submitters=submitters,write_pct=pct,budget_mib=cap)
for block in range(3):
    for kind in (['sqlite','rocks'] if block%2==0 else ['rocks','sqlite']):
        path=out/f'lifecycle-{block}-{kind}';prefix=f'lifecycle-{block}'
        for version in [0,1]:
            call(prefix+f'-ingest-{version}',kind,path,'ingest',count=100000,batch=1024,sizes='mixed',version=version)
            call(prefix+f'-read-{version}',kind,path,'read',count=100000,inventory=100000,distribution='sequential',sizes='mixed',version=version)
        call(prefix+'-cursor',kind,path,'cursor',count=100000,batch=128)
        call(prefix+'-delete',kind,path,'delete',start=50000,count=50000)
        for op in ['relocate','gc','compact']:call(prefix+'-'+op,kind,path,op)
        call(prefix+'-final-read',kind,path,'read',count=50000,inventory=50000,distribution='sequential',sizes='mixed',version=1)
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'build':build,'rows':rows},indent=2),encoding='utf-8');print(json.dumps({'status':'pass','host':a.host,'rows':len(rows)}))
