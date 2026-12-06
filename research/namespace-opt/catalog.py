"""Run only after timing: validate all persisted records/edges and live-root union."""
import argparse,json
from pathlib import Path
from optcommon import save
from nsmodel import Audit
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
out=Path(a.root)/f'namespace-opt-{a.host}-comparison';assert (out/'complete.json').exists();results=[]
for sample in json.loads((out/'samples.json').read_text()):
    if sample['block']!=4 or sample['group']!='scale' or sample['k']!=10000:continue
    path=Path(sample['path']);reader=Audit(path);db=reader.db;assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    records=0;edges=0;encoded=0;kinds={}
    for key,loc in db.execute('SELECT k,v FROM cas_records ORDER BY k'):
        kind,data,refs=reader.read(key);records+=1;encoded+=int.from_bytes(loc[12:16],'little');kinds[kind]=kinds.get(kind,0)+1
        expected=[(key+i.to_bytes(8,'big'),ref) for i,ref in enumerate(refs)]
        actual=db.execute('SELECT k,v FROM cas_edges WHERE k>=? AND k<? ORDER BY k',(key,key+b'\xff'*9)).fetchall();assert actual==expected
        for ref in refs:assert db.execute('SELECT 1 FROM cas_records WHERE k=?',(ref,)).fetchone()==(1,)
        edges+=len(refs)
    assert db.execute('SELECT count(*) FROM cas_edges').fetchone()[0]==edges
    bindings=0;roots=[]
    for key,value in db.execute("SELECT k,v FROM cas_bindings WHERE substr(k,1,1)=x'42'"):
        assert len(value)==33 and db.execute('SELECT 1 FROM cas_records WHERE k=?',(value[1:],)).fetchone()==(1,)
        bindings+=1;roots.append(value[1:])
    seen=set();live_bytes=0
    while roots:
        key=roots.pop()
        if key in seen:continue
        seen.add(key);loc=db.execute('SELECT v FROM cas_records WHERE k=?',(key,)).fetchone()[0];live_bytes+=int.from_bytes(loc[12:16],'little')
        roots.extend(row[0] for row in db.execute('SELECT v FROM cas_edges WHERE k>=? AND k<?',(key,key+b'\xff'*9)))
    unreachable_kinds={}
    for key, in db.execute('SELECT k FROM cas_records'):
        if key not in seen:
            kind,_,_=reader.read(key);unreachable_kinds[kind]=unreachable_kinds.get(kind,0)+1
    reader.close();files={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()};packs=sum(v for k,v in files.items() if k.startswith('pack-'))
    result=dict(version=sample['version'],count=sample['count'],records=records,edges=edges,bindings=bindings,kinds=kinds,unique_record_bytes=encoded,reachable_records=len(seen),unique_reachable_bytes=live_bytes,unreachable_records=records-len(seen),unreachable_kinds=unreachable_kinds,quiescent_files=files,pack_to_reachable=packs/live_bytes,owned_to_reachable=sum(files.values())/live_bytes)
    results.append(result);save(out/'catalog-audit.json',results);print(json.dumps(result),flush=True)
assert len(results)==9
save(out/'catalog-complete.json',dict(status='pass',catalogues=len(results)))
