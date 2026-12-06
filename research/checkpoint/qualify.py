import argparse,json,sqlite3,sys
from pathlib import Path
from cpcommon import Campaign,save,files,bounds,check_envelope
import nscommon
from nsmodel import audit,entry,canonical
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args();mode=int(a.version[2])
nscommon.Campaign=Campaign;base=Path(__file__).parent.parent/'namespace/qualify.py';scope={'__name__':'__main__','__file__':str(base)};exec(compile(base.read_text(),str(base),'exec'),scope)
c=scope['c'];note=scope['note'];init=scope['init'];cases=scope['cases'];(c.out/'complete.json').rename(c.out/'base-complete.json')
def proof(path,snapshot,changes,n=1000):return audit(path,snapshot,lambda i:entry(f'f{i:08}',changes.get(f'f{i:08}','7\n')))
def metric():return c.rows[-1]['value']['result']['checkpoint']
def edit(path,snapshot,generation,data,key='f00000000',**kw):return c.ns(path,'edit',snapshot=snapshot,head='main',generation=generation,edits=[dict(path=key,data=data)],**kw)
for q in [32<<20,64<<20,256<<20,4<<30]:
    path=init('facts-'+str(q),q);s=c.ns(path,'seed',count=1000,head='main');m=metric();meta,wal,tx=bounds(q);assert m['mode']==mode and m['quota']==q and m['metadata_reserve']==meta and m['wal_cap']==wal and m['transaction_reserve']==tx and 512<=m['sector_max']<=65536
    assert m['calls']==m['actual']+m['skipped'] and m['errors']==0;assert (m['actual']>0)==(mode==0)
    proof(path,s['snapshot'],{});check_envelope(path,q);note('runtime-policy-and-budget',quota=q,metrics=m)
# Pinned SQL snapshot is intentionally stronger than the production short guard.
q=32<<20;path=init('pinned-sql',q);s=c.ns(path,'seed',count=1000,head='main');snapshot=s['snapshot'];generation=1;changes={};reader=sqlite3.connect(path/'index.db',timeout=0);reader.execute('BEGIN');old=reader.execute('SELECT k,v FROM cas_bindings ORDER BY k').fetchall();events=[]
try:
    for i in range(256):
        before=files(path);wal=before.get('index.db-wal',0);_,cap,tx=bounds(q);must=mode==0 or wal+tx>cap or(mode==2 and wal>=8<<20);reject=must and wal>0
        r=edit(path,snapshot,generation,f'pinned-{i}',expect=2 if reject else 0)
        if reject:
            assert 'checkpoint busy' in r['value']['error'];assert {k:v for k,v in files(path).items() if k.startswith('pack-')}=={k:v for k,v in before.items() if k.startswith('pack-')};events.append(dict(iteration=i,rejected=True,inventory=check_envelope(path,q)));break
        snapshot=r['snapshot'];generation+=1;changes['f00000000']=f'pinned-{i}';m=metric();events.append(dict(iteration=i,metrics=m,inventory=check_envelope(path,q)))
        assert reader.execute('SELECT k,v FROM cas_bindings ORDER BY k').fetchall()==old
    else:raise AssertionError('checkpoint pressure not reached')
    assert generation>1 and (mode==0 or generation>2)
    h=c.ns(path,'head',head='main');assert h['snapshot']==snapshot and h['generation']==generation
    reader.rollback() # retain an idle connection so the WAL survives Store close
    for fault in ['checkpoint_before','checkpoint_after']:
        edit(path,snapshot,generation,'forced-fault',expect=86,fault=fault);c.ns(path,'inspect');h=c.ns(path,'head',head='main');assert h['snapshot']==snapshot and h['generation']==generation;check_envelope(path,q);note('forced-checkpoint-crash',fault=fault)
    r=edit(path,snapshot,generation,'released');snapshot=r['snapshot'];generation+=1;changes['f00000000']='released';proof(path,snapshot,changes);assert reader.execute('PRAGMA integrity_check').fetchone()==('ok',)
finally:reader.close()
save(c.out/'pinned-events.json',events);note('pinned-sql-backpressure-release-retry',successful_before_rejection=generation-2,events=len(events))
# Keep a connection open, but no SQL snapshot, across separate writer processes.
q=256<<20;path=init('idle-wal',q);s=c.ns(path,'seed',count=10000,head='main');snapshot=s['snapshot'];generation=1;changes={};idle=sqlite3.connect(path/'index.db',timeout=0);idle.execute('SELECT count(*) FROM cas_records').fetchone();assert not idle.in_transaction;events=[];actual=0
try:
    for i in range(256):
        edits=[dict(path=f'f{j*100:08}',data=f'idle-{i}-{j%4}') for j in range(100)];r=c.ns(path,'edit',snapshot=snapshot,head='main',generation=generation,edits=edits);m=metric();snapshot=r['snapshot'];generation+=1;changes.update((e['path'],e['data']) for e in edits);actual+=m['actual'];events.append(dict(iteration=i,metrics=m,inventory=check_envelope(path,q)))
        assert m['calls']==m['actual']+m['skipped'] and m['errors']==0
        if actual>=2:break
    else:raise AssertionError('two idle checkpoints not reached')
    proof(path,snapshot,changes,10000);assert idle.execute('PRAGMA integrity_check').fetchone()==('ok',)
finally:idle.close()
save(c.out/'idle-events.json',events);note('idle-connection-bounded-wal',iterations=len(events),actual_checkpoints=actual,max_wal=max(e['metrics']['wal_peak'] for e in events))
# Warm WAL remains across a process crash; reopen must use its committed end.
for fault in ['after_pack_write','after_pack_sync','before_index_commit','after_index_commit','checkpoint_after' if mode==0 else 'checkpoint_deferred']:
    q=64<<20;path=init('wal-crash-'+fault,q);s=c.ns(path,'seed',count=1000,head='main');idle=sqlite3.connect(path/'index.db',timeout=0);idle.execute('SELECT count(*) FROM cas_records').fetchone()
    try:
        warm=edit(path,s['snapshot'],1,'warm');assert files(path).get('index.db-wal',0)>0
        edit(path,warm['snapshot'],2,'fault',key='f00000001',expect=86,fault=fault);physical=check_envelope(path,q);inspection=c.ns(path,'inspect');h=c.ns(path,'head',head='main');committed=fault=='after_index_commit';assert h['generation']==(3 if committed else 2) and (h['snapshot']!=warm['snapshot'])==committed
        changes={'f00000000':'warm'}
        if committed:changes['f00000001']='fault'
        proof(path,h['snapshot'],changes);proof(path,s['snapshot'],{});assert idle.execute('PRAGMA integrity_check').fetchone()==('ok',)
        note('active-wal-crash-recovery',fault=fault,committed=committed,crash_inventory=physical)
    finally:idle.close()
for mib in range(32,4097):
    q=mib<<20;m,w,t=bounds(q);shm=((w//4120+4095)//4096+1)*32768
    assert t<=w and shm<=m//8 and m//4+w+m//8+m//8<=m
note('quota-equation-matrix',quotas=4065)
save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)));print(json.dumps(dict(status='pass',cases=len(cases),calls=len(c.rows))))
