import argparse,json,math,sqlite3,time
from pathlib import Path
from nscommon import Campaign,save
from nsmodel import audit,entry
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);samples=[];checks=[];seeds={}
def measured(path,group,inventory_count,block,**config):
    v=c.ns(path,**config);row=c.rows[-1];samples.append(dict(group=group,count=inventory_count,block=block,row=len(c.rows)-1,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],result=v));save(c.out/'samples.json',samples);return v
def check(name,**kw):checks.append(dict(check=name,**kw));save(c.out/'checks.json',checks);print(json.dumps(checks[-1]),flush=True)
for count in [10000,1000000,10000000]:
    path=c.out/f'cas-{count}';c.ns(path,'init',quota=4<<30);seed=measured(path,'initial',count,-1,action='seed',count=count,head='main');seeds[str(count)]=seed;save(c.out/'seeds.json',seeds)
    proof=audit(path,seed['snapshot'],lambda i:entry(f'f{i:08}'));assert proof['entries']==count;check('initial-full-stream-audit',count=count,**proof)
    last_control=None
    for block in range(5):
        for sample in range(20):
            i=(block*20+sample)*1009%count;edits=[dict(path=f'f{i:08}',data=f'one-{block}-{sample}')]
            v=measured(path,'edit-1',count,block,action='edit',snapshot=seed['snapshot'],edits=edits);assert c.ns(path,'lookup',snapshot=v['snapshot'],key=edits[0]['path'])['value']['entry']==entry(edits[0]['path'],edits[0]['data']);last_control=(edits,v)
        for k in [10,100]:
            edits=[dict(path=f'f{(i*1009+block)%count:08}',data=f'batch-{k}-{block}-{i}') for i in range(k)]
            v=measured(path,f'edit-{k}',count,block,action='edit',snapshot=seed['snapshot'],edits=edits)
            for e in [edits[0],edits[-1]]:assert c.ns(path,'lookup',snapshot=v['snapshot'],key=e['path'])['value']['entry']==entry(e['path'],e['data'])
        edits,want=last_control;rebuilt=measured(path,'full-rebuild-1',count,block,action='rebuild',count=count,edits=edits);assert rebuilt['snapshot']==want['snapshot'];check('full-rebuild-edit-equal',count=count,block=block,snapshot=rebuilt['snapshot'])
        for window in [32,128,1024]:
            start=count-window
            x=measured(path,f'seek-{window}',count,block,action='range',snapshot=seed['snapshot'],start=f'f{start:08}',limit=window)
            y=measured(path,f'ordinal-{window}',count,block,action='range',snapshot=seed['snapshot'],offset=start,limit=window)
            assert x['value']['entries']==y['value']['entries'] and x['value']['digest']==y['value']['digest'] and x['value']['count']==window
        check('block-complete',count=count,block=block)
    edits=[dict(path=f'f{i*(count//10000):08}',data=f'stress-{i%4}') for i in range(10000)]
    # Each candidate either completes or leaves an explicit native failure receipt.
    try:
        v=measured(path,'edit-10000',count,0,action='edit',snapshot=seed['snapshot'],edits=edits);step=count//10000
        proof=audit(path,v['snapshot'],lambda i:entry(f'f{i:08}',f'stress-{(i//step)%4}' if i%step==0 else '7\n'));check('stress-full-stream-audit',count=count,**proof)
    except Exception as exc:
        save(c.out/f'stress-{count}-failure.json',dict(error=repr(exc)));raise
    assert c.ns(path,'lookup',snapshot=seed['snapshot'],key='f00000000')['value']['entry']==entry('f00000000');check('old-root-retained',count=count)
# Sequential history on the largest inventory, with immutable old snapshots.
count=10000000;path=c.out/f'cas-{count}';current=seeds[str(count)];retained=[current];changes={};before=c.ns(path,'inspect')
for i in range(1000):
    key=f'f{(i*1009)%count:08}';data=f'history-{i}';changes[key]=data
    current=measured(path,'history-edit',count,i//100,action='edit',snapshot=current['snapshot'],head='main',generation=i+1,edits=[dict(path=key,data=data)]);retained.append(current)
    if i+1 in [100,1000]:
        for j in [0,1,(i+1)//2,i+1]:
            value=c.ns(path,'lookup',snapshot=retained[j]['snapshot'],key='f00000000')['value']['entry'];assert value==entry('f00000000','history-0' if j else '7\n')
        inv=c.rows[-1]['value']['result']['inventory'];db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close()
        # Exact encoded lengths are decoded from fixed-width locators.
        db=sqlite3.connect(path/'index.db');encoded=sum(int.from_bytes(row[0][12:16],'little') for row in db.execute('SELECT v FROM cas_records'));db.close()
        check('history-retention',snapshots=i+1,inventory=inv,unique_record_bytes=encoded,records=records,pack_to_catalogue_payload=inv['pack_bytes']/encoded)
proof=audit(path,current['snapshot'],lambda i:entry(f'f{i:08}',changes.get(f'f{i:08}','7\n')));check('history-full-stream-audit',count=count,**proof)
save(c.out/'complete.json',dict(status='pass',samples=len(samples),calls=len(c.rows),checks=len(checks)));print(json.dumps(dict(status='pass',samples=len(samples),calls=len(c.rows))))
