"""Serial paired comparison; each measured edit uses a fresh identical seed clone."""
import argparse,json,os,shutil,sqlite3,time
from pathlib import Path
from optcommon import Campaign,save,sha
from nsmodel import audit,entry,canonical

p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'namespace-opt-{a.host}-comparison';out.mkdir(exist_ok=False)
campaigns={v:Campaign(base,v,f'namespace-opt-{a.host}-{v}-benchmark',a.host) for v in ['n3','n4','n5']}
samples=[];checks=[];seeds={};c=campaigns['n3']
def note(name,**kw):
    checks.append(dict(check=name,**kw));save(out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
def inventory(path):
    db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close()
    files={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
    return dict(records=records,files=files,total=sum(files.values()),pack_bytes=sum(v for k,v in files.items() if k.startswith('pack-')))
for group,n in [('scale',n) for n in [10000,1000000,10000000]]+[('depth',n) for n in [1,16,128,1024]]:
    name=f'{group}-{n}';path=out/('seed-'+name);c.ns(path,'init',quota=4<<30)
    s=c.ns(path,'seed',head='main',**{('count' if group=='scale' else 'depth'):n})
    expected=(lambda i:entry(f'f{i:08}')) if group=='scale' else (lambda i:entry('/'.join(['d']*(i+1)),kind=0 if i+1==n else 1))
    proof=audit(path,s['snapshot'],expected);assert proof['entries']==n
    inv=inventory(path);hashes={p.name:sha(p) for p in path.iterdir() if p.is_file()}
    seeds[name]=dict(path=str(path),snapshot=s['snapshot'],root=s['root'],inventory=inv,hashes=hashes)
    save(out/'seeds.json',seeds);note('seed-full-audit',case=name,**proof)
for block in range(5):
    order=['n3','n4','n5'];order=order[block%3:]+order[:block%3]
    for group,n in [('scale',n) for n in [10000,1000000,10000000]]+[('depth',n) for n in [1,16,128,1024]]:
        seed=seeds[f'{group}-{n}'];ks=[1,10,100,10000] if group=='scale' else [1]
        for k in ks:
            if group=='scale':edits=[dict(path=f'f{i*(n//k):08}',data=f'paired-{i%4}') for i in range(k)]
            else:edits=[dict(path='/'.join(['d']*n),data='paired-deep')]
            roots=[]
            for version in order:
                c=campaigns[version];path=c.out/f'cas-{group}-{n}-k{k}-b{block}'
                start=time.perf_counter();shutil.copytree(seed['path'],path)
                for f in path.iterdir():
                    if f.is_file():
                        with f.open('r+b') as handle:os.fsync(handle.fileno())
                copy_seconds=time.perf_counter()-start
                before=inventory(path);assert before==seed['inventory']
                value=c.ns(path,'edit',snapshot=seed['snapshot'],head='main',generation=1,edits=edits)
                row=c.rows[-1];after=inventory(path);roots.append(value['snapshot'])
                sample=dict(version=version,group=group,count=n,k=k,block=block,order=order.index(version),path=str(path),row=len(c.rows)-1,copy_seconds=copy_seconds,before=before,after=after,result=value,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'])
                samples.append(sample);save(out/'samples.json',samples)
                for e in [edits[0],edits[-1]]:
                    assert c.ns(path,'lookup',snapshot=value['snapshot'],key=e['path'])['value']['entry']==entry(e['path'],e['data'])
                assert c.ns(path,'lookup',snapshot=seed['snapshot'],key=edits[0]['path'])['value']['entry']==entry(edits[0]['path'])
                head=c.ns(path,'head',head='main');assert head['snapshot']==value['snapshot'] and head['generation']==2
            assert len(set(roots))==1;note('paired-roots-and-lookups',group=group,count=n,k=k,block=block,snapshot=roots[0])
    note('block-complete',block=block,samples=len(samples))
save(out/'timing-complete.json',dict(status='pass',samples=len(samples)))
for s in samples:
    if s['block']!=4 or s['group']!='scale' or s['k']!=10000:continue
    n=s['count'];step=n//10000
    proof=audit(Path(s['path']),s['result']['snapshot'],lambda i:entry(f'f{i:08}',f'paired-{(i//step)%4}' if i%step==0 else '7\n'))
    note('final-full-audit',version=s['version'],count=n,**proof)
save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks)))
