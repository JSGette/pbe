"""Frozen serial layout/tail comparison; all native edit samples are retained."""
import argparse,json,os,shutil,sqlite3,time
from pathlib import Path
from layoutcommon import Campaign,save,sha
from layoutmodel import model

p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'namespace-layout-{a.host}-comparison';out.mkdir(exist_ok=False)
versions=['n6a','n7a','n8b'];cs={v:Campaign(base,v,f'namespace-layout-{a.host}-{v}-benchmark',a.host) for v in ['n5']+versions}
models={v:model(v) for v in cs};samples=[];checks=[];seeds={};roots={};digests={}
groups=[('scale',n) for n in [10000,1000000,10000000]]+[('depth',n) for n in [1,16,128,1024]]+[('ladder-shared',1024),('ladder-unique',1024)]
def note(name,**kw):
    checks.append(dict(check=name,**kw));save(out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
def inventory(path):
    db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close()
    files={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
    return dict(records=records,files=files,total=sum(files.values()),pack_bytes=sum(v for k,v in files.items() if k.startswith('pack-')))
def expected(group,n,edits=()):
    entry=models['n6a'].entry;changes={e['path']:e['data'] for e in edits}
    if group=='scale':return lambda i:entry(f'f{i:08}',changes.get(f'f{i:08}','7\n'))
    if group=='depth':return lambda i:entry('/'.join(['d']*(i+1)),changes.get('/'.join(['d']*(i+1)),'7\n'),kind=0 if i+1==n else 1)
    es=[]
    for i in range(1,n):
        path='/'.join(['d']*i);es.append(entry(path,kind=1));path+='/f';es.append(entry(path,changes.get(path,f'ladder-{i if group.endswith("unique") else i%4}')))
    es.sort(key=lambda e:e['path'].lower());return es.__getitem__
def editset(group,n,k):
    if group=='scale':return [dict(path=f'f{i*(n//k):08}',data=f'layout-{i%4}') for i in range(k)]
    return [dict(path='/'.join(['d']*(n if group=='depth' else n-1))+('' if group=='depth' else '/f'),data='layout-deep' if group=='depth' else 'layout-ladder')]
def fullcheck(version,path,snapshot,group,n,edits,kind):
    proof=models[version].audit(path,snapshot,expected(group,n,edits));assert proof['entries']==(2*(n-1) if group.startswith('ladder') else n)
    scan=cs[version].ns(path,'scan',snapshot=snapshot)['value'];assert scan['count']==proof['entries']
    key=(kind,group,n,len(edits));old=digests.setdefault(key,scan['digest']);assert old==scan['digest']
    note(kind,version=version,group=group,count=n,k=len(edits),semantic_digest=scan['digest'],**proof)
for group,n in groups:
    for v in versions:
        c=cs[v];path=out/f'seed-{v}-{group}-{n}';c.ns(path,'init',quota=4<<30)
        cfg={'count':n} if group=='scale' else {'depth':n}
        if group.startswith('ladder'):cfg.update(ladder=True,unique=group.endswith('unique'))
        s=c.ns(path,'seed',head='main',**cfg);fullcheck(v,path,s['snapshot'],group,n,[],'seed-full-audit')
        key=f'{v}-{group}-{n}';seeds[key]=dict(path=str(path),snapshot=s['snapshot'],root=s['root'],inventory=inventory(path),hashes={p.name:sha(p) for p in path.iterdir() if p.is_file()});save(out/'seeds.json',seeds)
def measure(v,group,n,k,block,order,study):
    seed=seeds[f'{"n6a" if v=="n5" else v}-{group}-{n}'];c=cs[v];edits=editset(group,n,k);path=c.out/f'cas-{study}-{group}-{n}-k{k}-b{block}'
    start=time.perf_counter();shutil.copytree(seed['path'],path)
    for f in path.iterdir():
        if f.is_file():
            with f.open('r+b') as handle:os.fsync(handle.fileno())
    copy_seconds=time.perf_counter()-start;before=inventory(path);assert before==seed['inventory']
    result=c.ns(path,'edit',snapshot=seed['snapshot'],head='main',generation=1,edits=edits);row=c.rows[-1]
    s=dict(study=study,version=v,group=group,count=n,k=k,block=block,order=order.index(v),path=str(path),row=len(c.rows)-1,copy_seconds=copy_seconds,before=before,after=inventory(path),result=result,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],cpu_ns=row['os_process_cpu_ns'],phase_trace=row['value']['result'].get('phase_trace'))
    samples.append(s);save(out/'samples.json',samples)
    oldroot=roots.setdefault((study,v,group,n,k),result['snapshot']);assert oldroot==result['snapshot']
    for e in {e['path']:e for e in [edits[0],edits[-1]]}.values():
        assert c.ns(path,'lookup',snapshot=result['snapshot'],key=e['path'])['value']['entry']==models[v].entry(e['path'],e['data'])
    olddata='7\n' if not group.startswith('ladder') else f'ladder-{n-1 if group.endswith("unique") else (n-1)%4}'
    assert c.ns(path,'lookup',snapshot=seed['snapshot'],key=edits[0]['path'])['value']['entry']==models[v].entry(edits[0]['path'],olddata)
    head=c.ns(path,'head',head='main');assert head['snapshot']==result['snapshot'] and head['generation']==2
    return s
for block in range(5):
    order=versions[block%3:]+versions[:block%3]
    for group,n in groups:
        for k in ([1,100] if group=='scale' else [1]):
            for v in order:measure(v,group,n,k,block,order,'layout')
    note('layout-block-complete',block=block,samples=len(samples))
for block in range(30):
    order=['n5','n6a'] if block%2==0 else ['n6a','n5'];pair=[measure(v,'scale',10000000,100,block,order,'tail') for v in order]
    assert pair[0]['result']==pair[1]['result'];note('tail-pair-exact-root-counters',block=block,snapshot=pair[0]['result']['snapshot'])
save(out/'timing-complete.json',dict(status='pass',samples=len(samples)));assert len(samples)==240
for s in samples:
    if s['study']=='layout' and s['block']==4:fullcheck(s['version'],Path(s['path']),s['result']['snapshot'],s['group'],s['count'],editset(s['group'],s['count'],s['k']),'final-full-audit')
save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks)))
