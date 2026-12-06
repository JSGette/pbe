"""Frozen serial checkpoint comparison; clones, failures and all outliers retained."""
import argparse,json,os,shutil,sqlite3,time
from pathlib import Path
from cpcommon import Campaign,save,sha,bounds
import nsmodel as model

p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'checkpoint-{a.host}-comparison';out.mkdir(exist_ok=False)
versions=['cp0','cp1','cp2'];cs={v:Campaign(base,v,f'checkpoint-{a.host}-{v}-benchmark',a.host) for v in ['n6a']+versions}
samples=[];checks=[];seeds={};roots={};groups=[('scale',n) for n in [10000,1000000,10000000]]+[('depth',1024),('ladder-unique',1024)]

def note(name,**kw):
    checks.append(dict(check=name,**kw));save(out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
def inventory(path):
    db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close()
    fs={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
    return dict(records=records,files=fs,total=sum(fs.values()),pack_bytes=sum(v for k,v in fs.items() if k.startswith('pack-')))
def expected(group,n,edits=()):
    changes={e['path']:e['data'] for e in edits}
    if group=='scale':return lambda i:model.entry(f'f{i:08}',changes.get(f'f{i:08}','7\n'))
    if group=='depth':return lambda i:model.entry('/'.join(['d']*(i+1)),changes.get('/'.join(['d']*(i+1)),'7\n'),kind=0 if i+1==n else 1)
    es=[]
    for i in range(1,n):
        path='/'.join(['d']*i);es.append(model.entry(path,kind=1));path+='/f';es.append(model.entry(path,changes.get(path,f'ladder-{i}')))
    es.sort(key=lambda e:e['path'].lower());return es.__getitem__
def editset(group,n,k):
    if group=='scale':return [dict(path=f'f{i*(n//k):08}',data=f'checkpoint-{i%4}') for i in range(k)]
    return [dict(path='/'.join(['d']*(n if group=='depth' else n-1))+('' if group=='depth' else '/f'),data='checkpoint-deep' if group=='depth' else 'checkpoint-ladder')]
def fullcheck(path,snapshot,group,n,edits,kind,version):
    proof=model.audit(path,snapshot,expected(group,n,edits));assert proof['entries']==(2*(n-1) if group=='ladder-unique' else n)
    note(kind,version=version,group=group,count=n,k=len(edits),**proof)
def clone(src,dest):
    shutil.copytree(src,dest)
    for f in dest.iterdir():
        if f.is_file():
            with f.open('r+b') as handle:os.fsync(handle.fileno())

previous=json.loads((base/f'namespace-layout-{a.host}-comparison/seeds.json').read_text())
for group,n in groups:
    source=previous[f'n6a-{group}-{n}'];src=Path(source['path']);hashes={p.name:sha(p) for p in src.iterdir() if p.is_file()};assert hashes==source['hashes']
    path=out/f'seed-{group}-{n}';clone(src,path);assert {p.name:sha(p) for p in path.iterdir() if p.is_file()}==hashes
    assert inventory(path)==source['inventory'];seeds[f'{group}-{n}']=dict(source,source_path=str(src),path=str(path));save(out/'seeds.json',seeds)
    fullcheck(path,source['snapshot'],group,n,[],'seed-full-audit','n6a')

def measure(v,group,n,k,block,order,study):
    seed=seeds[f'{group}-{n}'];c=cs[v];edits=editset(group,n,k);path=c.out/f'cas-{study}-{group}-{n}-k{k}-b{block}'
    start=time.perf_counter();clone(seed['path'],path);copy_seconds=time.perf_counter()-start;before=inventory(path);assert before==seed['inventory']
    result=c.ns(path,'edit',snapshot=seed['snapshot'],head='main',generation=1,edits=edits);row=c.rows[-1];cp=row['value']['result'].get('checkpoint')
    if v!='n6a':
        assert cp['mode']==int(v[-1]) and cp['calls']==cp['actual']+cp['skipped'] and cp['errors']==0
        assert cp['wal_peak']<=cp['wal_cap'] and cp['metadata_peak']<=cp['metadata_reserve'] and cp['owned_peak']<=cp['quota']
        assert bounds(cp['quota'])==(cp['metadata_reserve'],cp['wal_cap'],cp['transaction_reserve'])
    s=dict(study=study,version=v,group=group,count=n,k=k,block=block,order=order.index(v),path=str(path),row=len(c.rows)-1,copy_seconds=copy_seconds,before=before,after=inventory(path),result=result,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],cpu_ns=row['os_process_cpu_ns'],phase_trace=row['value']['result'].get('phase_trace'),checkpoint=cp)
    samples.append(s);save(out/'samples.json',samples)
    assert roots.setdefault((group,n,k),result)==result
    for e in {e['path']:e for e in [edits[0],edits[-1]]}.values():
        assert c.ns(path,'lookup',snapshot=result['snapshot'],key=e['path'])['value']['entry']==model.entry(e['path'],e['data'])
    olddata='7\n' if group!='ladder-unique' else f'ladder-{n-1}'
    assert c.ns(path,'lookup',snapshot=seed['snapshot'],key=edits[0]['path'])['value']['entry']==model.entry(edits[0]['path'],olddata)
    head=c.ns(path,'head',head='main');assert head['snapshot']==result['snapshot'] and head['generation']==2
    return s
for block in range(5):
    order=versions[block%3:]+versions[:block%3]
    for group,n in groups:
        for k in ([1,100,10000] if group=='scale' else [1]):
            triplet=[measure(v,group,n,k,block,order,'layout') for v in order];assert all(s['result']==triplet[0]['result'] for s in triplet)
    note('layout-block-complete',block=block,samples=len(samples))
for block in range(30):
    order=versions[block%3:]+versions[:block%3];triplet=[measure(v,'scale',10000000,100,block,order,'tail') for v in order]
    assert all(s['result']==triplet[0]['result'] for s in triplet);note('tail-triple-exact-root-counters',block=block,snapshot=triplet[0]['result']['snapshot'])
for block in range(5):
    order=['n6a','cp0'] if block%2==0 else ['cp0','n6a'];pair=[measure(v,'scale',10000000,100,block,order,'instrumentation') for v in order];assert pair[0]['result']==pair[1]['result']
save(out/'timing-complete.json',dict(status='pass',samples=len(samples)));assert len(samples)==265
for s in samples:
    if s['study']=='layout' and s['block']==4 and (s['group']!='scale' or (s['count']==10000000 and s['k']==10000)):
        fullcheck(Path(s['path']),s['result']['snapshot'],s['group'],s['count'],editset(s['group'],s['count'],s['k']),'final-full-audit',s['version'])
save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks)))
