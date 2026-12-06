"""Same measured v9 Store and payloads; only physical records-table layout differs."""
import argparse, hashlib, json, shutil, sqlite3, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'g2suite'))
from runner import Runner

p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/'readpath-layout-v2';out.mkdir(exist_ok=False)
build=json.loads((base/'build-v9/build.json').read_text(encoding='utf-8'))
binary=build['binary'];assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest()==binary['sha256']
for path in [Path(__file__),HERE/'PROTOCOL.md']:shutil.copy2(path,out/path.name)
r=Runner(binary['path'],out/'native');rows=[];roots={}

def call(layout,action,**kw):
    row=r.call(dict(op='p04',action=action,path=str(out/(layout+'.db')),**kw))
    assert row['value']['status']=='pass'
    rows.append(dict(layout=layout,action=action,config=kw,**row));return row['value']['result']

for layout in ['without-rowid','rowid']:
    if layout=='rowid':
        con=sqlite3.connect(out/(layout+'.db'))
        con.execute('CREATE TABLE records(id TEXT PRIMARY KEY NOT NULL,kind TEXT NOT NULL,data BLOB NOT NULL,refs BLOB NOT NULL)')
        con.commit();con.close()
    v=call(layout,'seed',count=64);roots[layout]=v['root']
    con=sqlite3.connect(out/(layout+'.db'))
    assert con.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
    assert not con.execute('PRAGMA foreign_key_check').fetchall()
    con.close()
assert len(set(roots.values()))==1
assert roots['rowid']=='538c7bf19c799eb7079ae2406e9e32a6b7785369873202d3576b38a214596e12'
digests={}
for indices in [[],[0],[0,31,63],list(range(64))]:
    h=hashlib.sha256()
    for i in indices:
        n=(1<<20)-16;cycle=bytes((i*37+j)%251 for j in range(251))
        h.update(i.to_bytes(8,'little')+bytes(8)+(cycle*((n+250)//251))[:n])
    digests[tuple(indices)]=h.hexdigest()
for block in range(5):
    order=['without-rowid','rowid'] if block%2==0 else ['rowid','without-rowid']
    for indices in [[],[0],[0,31,63],list(range(64))]:
        for layout in order:
            v=call(layout,'read',indices=indices)
            assert v['root']==roots[layout] and v['digest']==digests[tuple(indices)]
            assert v['record_reads']==1+len(indices) and v['loaded_payload_bytes']==len(indices)*(1<<20)
            access=v['lookup']['sql_access'];assert access['denied']==0
            assert set(access['reads'])<=set(['records','bindings','leases'])
            assert set(access['writes'])<=set(['leases'])
            rows[-1]['block']=block
result={'status':'pass','host':a.host,'binary':binary,'roots':roots,'rows':rows,
        'scope':'fresh processes; cache uncontrolled; identical durable lease protocol and native binary; only records table layout differs'}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'status':'pass','host':a.host,'rows':len(rows),'roots':roots}))
