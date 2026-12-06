"""Create-only b4 reuse; graph/GC streaming and real CAS256 fixture adapter."""
import argparse,hashlib,json,re,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args();base=Path(a.root);dest=base/('cas-scale-source-'+a.version);shutil.copytree(base/'build-b4/source',dest)
def edit(name,pairs):
    path=dest/'src'/name;s=path.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(name,old[:90],s.count(old));s=s.replace(old,new)
    path.write_text(s,encoding='utf-8',newline='\n')
for name in ['streaming.rs','cas_store.rs','scale_ops.rs']:shutil.copy2(HERE/name,dest/'src'/name)
edit('composition.rs',[
 ('let began=Instant::now();let dir=', 'let began=Instant::now();if c["action"]=="corpus"{return make_corpus(c);}let dir='),
 ('"atomic"].contains(&shape)','"atomic","fanin","stream"].contains(&shape)'),
 ('else{100000}','else{1000000}'),
 ('"seed"=>{let count=', '"scale-seed"=>scale_seed(&mut s,q,c)?,"scale-read"=>scale_read(&mut s,c)?,"scale-closure"=>scale_closure(&mut s,q,c)?,"scale-count"=>scale_count(&s)?,\n  "seed"=>{let count='),
])
path=dest/'src/composition.rs';s=path.read_text();assert s.count('(32<<20..=1<<30).contains(&q)')==2;s=s.replace('(32<<20..=1<<30).contains(&q)','(32<<20..=256u64<<30).contains(&q)');s+='\ninclude!("scale_ops.rs");\n';path.write_text(s,encoding='utf-8',newline='\n')
edit('arena.rs',[
 ('total<=1<<30','total<=256u64<<30'),
 ('db.execute_batch("PRAGMA cache_spill=OFF; PRAGMA wal_autocheckpoint=0; PRAGMA temp_store=MEMORY; PRAGMA cache_size=-8192; PRAGMA busy_timeout=0;")?', 'db.execute_batch(&format!("PRAGMA cache_spill=OFF; PRAGMA wal_autocheckpoint=0; PRAGMA temp_store=MEMORY; PRAGMA cache_size=-{}; PRAGMA busy_timeout=0;",crate::budget::ledger().cap/8/1024))?')])
edit('eval_bridge.rs',[
 ('else{100000}','else{1000000}'),
 ('db.execute(&format!("DELETE FROM {table}"),[])?;crate::composition::checkpoint(&db)?;','clear_table(&db,table)?;'),
 ('let prepare=Instant::now();let expected;','let prepare=Instant::now();let expected;let mut seed_writes=0u64;'),
 ('"fanout"=>{','"fanout"|"stream"=>{'),
 ('"fanout"|"stream"=>{add.execute(params![0,JOIN,1,0,n])?;','"fanout"|"stream"=>{add.execute(params![0,if shape=="stream"{STREAM}else{JOIN},1,0,n])?;'),
 ('"hot"=>{','"hot"|"fanin"=>{'),
])
path=dest/'src/eval_bridge.rs';s=path.read_text();s,n=re.subn(r'add.execute\(params!\[(.*?)\]\)\?;',r'seed_node(&e.db,&mut add,&mut seed_writes,\1)?;',s);assert n==20,n
s+='\ninclude!("streaming.rs");\n';path.write_text(s,encoding='utf-8',newline='\n')
receipt=dict(parent='immutable b4',version=a.version,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('cas-scale-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
