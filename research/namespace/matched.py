"""Equal logical CAS state controls; supplemental protocol, serial operations."""
import argparse,json,sqlite3
from pathlib import Path
from nscommon import Campaign,save
from nsmodel import audit,entry
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args();c=Campaign(a.root,a.version,a.name,a.host);samples=[];checks=[]
def measured(path,group,inventory_count,block,**config):
    v=c.ns(path,**config);row=c.rows[-1];samples.append(dict(group=group,count=inventory_count,block=block,row=len(c.rows)-1,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],result=v));save(c.out/'samples.json',samples);return v
def state(path):
    db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];bindings=db.execute("SELECT count(*) FROM cas_bindings WHERE substr(k,1,1)=x'42'").fetchone()[0];db.close();return dict(records=records,bindings=bindings,pack_bytes=sum(p.stat().st_size for p in path.glob('pack-*.dat')))
def check(name,**kw):checks.append(dict(check=name,**kw));save(c.out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
for count in [10000,1000000,10000000]:
    paths={kind:c.out/f'{kind}-{count}' for kind in ['edit','rebuild']};seeds={}
    for kind,path in paths.items():c.ns(path,'init',quota=4<<30);seeds[kind]=c.ns(path,'seed',count=count)
    assert seeds['edit']['snapshot']==seeds['rebuild']['snapshot'] and state(paths['edit'])==state(paths['rebuild'])
    for block in range(5):
        edits=[dict(path=f'f{(block*1009)%count:08}',data=f'matched-{block}')];values={}
        for kind in (['edit','rebuild'] if block%2==0 else ['rebuild','edit']):
            config=dict(action=kind,edits=edits)
            if kind=='edit':config['snapshot']=seeds[kind]['snapshot']
            else:config['count']=count
            values[kind]=measured(paths[kind],'matched-'+kind,count,block,**config)
        assert values['edit']['snapshot']==values['rebuild']['snapshot'];left,right=state(paths['edit']),state(paths['rebuild']);assert left==right,(left,right);check('matched-root-and-catalogue-size',count=count,block=block,state=left,snapshot=values['edit']['snapshot'])
    for kind in paths:
        proof=audit(paths[kind],values[kind]['snapshot'],lambda i:entry(f'f{i:08}',f'matched-4' if i==(4*1009)%count else '7\n'));check('matched-full-stream-audit',count=count,kind=kind,**proof)
path=c.out/'deep';c.ns(path,'init',quota=512<<20)
for depth in [1,16,128,1024]:
    seed=c.ns(path,'seed',depth=depth)
    for block in range(5):
        key='/'.join(['d']*depth);v=measured(path,'depth-edit',depth,block,action='edit',snapshot=seed['snapshot'],edits=[dict(path=key,data=f'depth-{block}')]);assert c.ns(path,'lookup',snapshot=v['snapshot'],key=key)['value']['entry']==entry(key,f'depth-{block}')
    check('depth-complete',depth=depth)
save(c.out/'complete.json',dict(status='pass',samples=len(samples),calls=len(c.rows),checks=len(checks)));print(json.dumps(dict(status='pass',samples=len(samples),calls=len(c.rows))))
