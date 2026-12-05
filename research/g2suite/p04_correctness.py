"""Original Store large-value selective-demand oracle and negative cases."""
import argparse,hashlib,json,sqlite3
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False);build=json.loads((base/f'build-{a.version}/build.json').read_text());r=Runner(build['binary']['path'],out/'native');db=out/'chunks.db';cases=[]
def call(action,**kw):return r.call(dict(op='p04',action=action,path=str(db),**kw))
def chunk(i):
    n=(1<<20)-16;cycle=bytes((i*37+j)%251 for j in range(251));return i.to_bytes(8,'little')+bytes(8)+(cycle*((n+250)//251))[:n]
seed=call('seed',count=64)['value']['result'];ids=seed['chunks']
for indices in [[],[0],[63],[0,31,63],list(range(64))]:
    v=call('read',indices=indices)['value']['result'];digest=hashlib.sha256()
    for i in indices:digest.update(chunk(i))
    assert v['digest']==digest.hexdigest() and v['record_reads']==1+len(indices) and v['loaded_payload_bytes']==len(indices)*(1<<20)
    assert not v['lookup']['sql_access']['denied'];cases.append({'case':'selective-read','indices':indices,'bytes':v['loaded_payload_bytes'],'pass':True})
row=r.call(dict(op='p04',action='read',path=str(db),indices=[64]),expect=2);assert 'out of bounds' in row['value']['error']
assert call('counts')['value']['result']['leases']==0
cases.append({'case':'invalid-index-releases-lease','pass':True})
row=r.call(dict(op='p04',action='read',path=str(db),context='wrong',indices=[]),expect=2);cases.append({'case':'wrong-context','pass':True})
con=sqlite3.connect(db);old=con.execute('SELECT data FROM records WHERE id=?',(ids[31],)).fetchone()[0];con.execute("UPDATE records SET data=X'00' WHERE id=?",(ids[31],));con.commit();con.close();r.log({'kind':'fault','case':'corrupt-requested-chunk','id':ids[31]})
r.call(dict(op='p04',action='read',path=str(db),indices=[31]),expect=2);assert call('counts')['value']['result']['leases']==0
call('read',indices=[0]);cases.append({'case':'corruption-only-on-demanded-chunk','pass':True})
con=sqlite3.connect(db);con.execute('UPDATE records SET data=? WHERE id=?',(old,ids[31]));con.commit();con.close();r.log({'kind':'repair-test-fixture','id':ids[31]})
call('read',indices=[31]);call('revoke');r.call(dict(op='p04',action='read',path=str(db),indices=[]),expect=2);cases.append({'case':'revocation','pass':True})
call('gc');counts=call('counts')['value']['result'];assert counts=={'bindings':1,'edges':64,'leases':0,'records':65}
cases.append({'case':'revocation-keeps-owned-retention','pass':True})
con=sqlite3.connect(db);con.execute('DELETE FROM bindings');con.commit();con.close();r.log({'kind':'release-fixture-binding','reason':'revocation blocks admission but retains owned root until unbind'})
call('gc');counts=call('counts')['value']['result'];assert all(v==0 for k,v in counts.items() if isinstance(v,int))
receipt={'status':'pass','binary':build['binary'],'cases':cases,'count':len(cases),'chunk_ids':ids,'root':seed['root']}
(out/'result.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps({'status':'pass','count':len(cases),'root':seed['root']}))
