"""Frozen serial edit/lookup/deep-tail corpus; retain all observations."""
import argparse,json,os,shutil,sqlite3,time
from pathlib import Path
from refscommon import Campaign,save,sha
from refmodel import model
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root)
versions=['n6a','n8b','n9a']
for v in versions:assert json.loads((base/f'namespace-refs-{a.host}-{v}-qualification/complete.json').read_text())['status']=='pass'
out=base/f'namespace-refs-{a.host}-comparison';out.mkdir(exist_ok=False)
cs={v:Campaign(base,v,f'namespace-refs-{a.host}-{v}-benchmark',a.host) for v in versions};models={v:model(v) for v in versions}
samples=[];checks=[];seeds={};roots={};digests={}
groups=[(g,n) for g in ['ladder-shared','ladder-unique'] for n in [64,512,1024]]+[('depth',1024)]+[('scale',n) for n in [10000,1000000,10000000]]+[('flat-unique',10000)]
previous_path=base/f'namespace-layout-{a.host}-comparison/seeds.json'
previous=json.loads(previous_path.read_text()) if previous_path.exists() else {}
def note(name,**kw):
    checks.append(dict(check=name,**kw));save(out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
def inventory(path):
    db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close();fs={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
    return dict(records=records,files=fs,total=sum(fs.values()),pack_bytes=sum(v for k,v in fs.items() if k.startswith('pack-')))
def clone(src,dest):
    shutil.copytree(src,dest)
    for f in dest.iterdir():
        if f.is_file():
            with f.open('r+b') as handle:os.fsync(handle.fileno())
def expected(group,n,edits=()):
    entry=models['n6a'].entry;changes={e['path']:e['data'] for e in edits}
    if group=='scale':return lambda i:entry(f'f{i:08}',changes.get(f'f{i:08}','7\n'))
    if group=='flat-unique':return lambda i:entry(f'u{i:05}',changes.get(f'u{i:05}',f'unique-{i}'))
    if group=='depth':return lambda i:entry('/'.join(['d']*(i+1)),changes.get('/'.join(['d']*(i+1)),'7\n'),kind=0 if i+1==n else 1)
    es=[]
    for i in range(1,n):
        path='/'.join(['d']*i);es.append(entry(path,kind=1));path+='/f';es.append(entry(path,changes.get(path,f'ladder-{i if group.endswith("unique") else i%4}')))
    es.sort(key=lambda e:e['path'].lower());return es.__getitem__
def editset(group,n,k):
    if group=='scale':return [dict(path=f'f{i*(n//k):08}',data=f'refs-{i%4}') for i in range(k)]
    if group=='flat-unique':return [dict(path=f'u{n-1:05}',data='refs-unique')]
    return [dict(path='/'.join(['d']*(n if group=='depth' else n-1))+('' if group=='depth' else '/f'),data='refs-deep' if group=='depth' else 'refs-ladder')]
def fullcheck(v,path,snapshot,group,n,edits,kind):
    proof=models[v].audit(path,snapshot,expected(group,n,edits));count=2*(n-1) if group.startswith('ladder') else n;assert proof['entries']==count
    scan=cs[v].ns(path,'scan',snapshot=snapshot)['value'];assert scan['count']==count
    key=(kind,group,n,len(edits));assert digests.setdefault(key,scan['digest'])==scan['digest'];note(kind,version=v,group=group,count=n,k=len(edits),semantic_digest=scan['digest'],**proof)
for group,n in groups:
    for v in versions:
        key=f'{v}-{group}-{n}';path=out/('seed-'+key);old=previous.get(key)
        if old is not None:
            src=Path(old['path']);hashes={p.name:sha(p) for p in src.iterdir() if p.is_file()};assert hashes==old['hashes'];clone(src,path);assert {p.name:sha(p) for p in path.iterdir() if p.is_file()}==hashes
            s=dict(snapshot=old['snapshot'],root=old['root']);assert inventory(path)==old['inventory'];note('immutable-seed-reused',version=v,group=group,count=n,source=str(src),hashes=hashes)
        else:
            c=cs[v];c.ns(path,'init',quota=4<<30);cfg={'count':n} if group=='scale' else {'depth':n}
            if group.startswith('ladder'):cfg.update(ladder=True,unique=group.endswith('unique'))
            if group=='flat-unique':cfg=dict(entries=[dict(path=f'u{i:05}',data=f'unique-{i}') for i in range(n)])
            s=c.ns(path,'seed',head='main',**cfg)
        fullcheck(v,path,s['snapshot'],group,n,[],'seed-full-audit');seeds[key]=dict(path=str(path),snapshot=s['snapshot'],root=s['root'],inventory=inventory(path),hashes={p.name:sha(p) for p in path.iterdir() if p.is_file()});save(out/'seeds.json',seeds)
def measure(v,group,n,k,block,order,study,action):
    seed=seeds[f'{v}-{group}-{n}'];c=cs[v];path=c.out/f'cas-{study}-{action}-{group}-{n}-k{k}-b{block}';start=time.perf_counter();clone(seed['path'],path);copy_seconds=time.perf_counter()-start;before=inventory(path);assert before==seed['inventory']
    edits=editset(group,n,k) if action=='edit' else []
    if action=='edit':result=c.ns(path,'edit',snapshot=seed['snapshot'],head='main',generation=1,edits=edits)
    else:
        index=2*(n-1)-1 if group.startswith('ladder') else n-1;want=expected(group,n)(index)
        # Sorted ladder's final entry is shallow; explicitly request deepest file.
        if group.startswith('ladder'):key='/'.join(['d']*(n-1))+'/f';want=models[v].entry(key,f'ladder-{n-1 if group.endswith("unique") else (n-1)%4}')
        result=c.ns(path,'lookup',snapshot=seed['snapshot'],key=want['path']);assert result['value']['entry']==want
    row=c.rows[-1];after=inventory(path);s=dict(study=study,action=action,version=v,group=group,count=n,k=k,block=block,order=order.index(v),path=str(path),row=len(c.rows)-1,copy_seconds=copy_seconds,before=before,after=after,result=result,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],cpu_ns=row['os_process_cpu_ns'],phase_trace=row['value']['result']['phase_trace'])
    samples.append(s);save(out/'samples.json',samples);assert roots.setdefault((action,v,group,n,k),result)==result
    if action=='lookup':assert before==after
    else:
        for e in {e['path']:e for e in [edits[0],edits[-1]]}.values():assert c.ns(path,'lookup',snapshot=result['snapshot'],key=e['path'])['value']['entry']==models[v].entry(e['path'],e['data'])
        olddata='7\n' if group in ['scale','depth'] else f'unique-{n-1}' if group=='flat-unique' else f'ladder-{n-1 if group.endswith("unique") else (n-1)%4}'
        assert c.ns(path,'lookup',snapshot=seed['snapshot'],key=edits[0]['path'])['value']['entry']==models[v].entry(edits[0]['path'],olddata)
        head=c.ns(path,'head',head='main');assert head['snapshot']==result['snapshot'] and head['generation']==2
    return s
for block in range(5):
    order=versions[block%3:]+versions[:block%3]
    for group,n in groups:
        for k in ([1,100,10000] if group=='scale' else [1]):
            for v in order:measure(v,group,n,k,block,order,'matrix','edit')
        for v in order:measure(v,group,n,0,block,order,'matrix','lookup')
    note('matrix-block-complete',block=block,samples=len(samples))
for block in range(30):
    order=versions[block%3:]+versions[:block%3]
    for v in order:measure(v,'ladder-unique',1024,1,block,order,'tail','edit')
    note('tail-triple-complete',block=block,samples=len(samples))
assert len(samples)==510;save(out/'timing-complete.json',dict(status='pass',samples=len(samples)))
for s in samples:
    if s['study']=='matrix' and s['action']=='edit' and s['block']==4 and(s['group']!='scale' or s['k']==10000):fullcheck(s['version'],Path(s['path']),s['result']['snapshot'],s['group'],s['count'],editset(s['group'],s['count'],s['k']),'final-full-audit')
probes=[]
for writer in versions:
    for reader in versions:
        if reader==writer:continue
        seed=seeds[f'{writer}-flat-unique-10000'];r=cs[reader].ns(Path(seed['path']),'lookup',snapshot=seed['snapshot'],key='u00000',expect=2);assert r['value']['error']=='invalid namespace snapshot';probes.append(dict(writer=writer,reader=reader,exit_code=r['exit_code'],error=r['value']['error']))
save(out/'format-probe.json',dict(status='pass',checks=probes));save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks)))
