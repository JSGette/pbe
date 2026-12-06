"""Measure the cost of a stalled reader: WAL, pending garbage, GC and file reclaim."""
import argparse,hashlib,json,shutil,sqlite3,time
from pathlib import Path
from common import HERE,Runner,Holder,call,seed,sql,digest,save
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--version',default='rp2');p.add_argument('--proof',default='readpath-proof-v3');p.add_argument('--name',default='readpath-retention-v1');p.add_argument('--modes',nargs='+',default=['durable','epoch']);a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False)
build=json.loads((base/f'build-{a.version}/build.json').read_text(encoding='utf-8'));proof=json.loads((base/a.proof/'result.json').read_text(encoding='utf-8'));assert build['binary']==proof['binary']
binary=build['binary'];assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest()==binary['sha256']
for path in [Path(__file__),HERE/'common.py',HERE/'EPOCH-PROTOCOL.md',HERE/'SHORT-EPOCH-PROTOCOL.md']:shutil.copy2(path,out/path.name)
r=Runner(binary['path'],out/'native');rows=[]
def sizes(path):return {suffix:path.with_name(path.name+suffix).stat().st_size if path.with_name(path.name+suffix).exists() else 0 for suffix in ['','-wal','-shm']}
def snapshot(path,mode,phase,**kw):
    value=dict(mode=mode,phase=phase,sizes=sizes(path),records=sql(r,path,'SELECT count(*) FROM records')[0][0],**kw)
    rows.append(value);r.log(dict(kind='retention_snapshot',**value));return value
for mode in a.modes:
    path=out/(mode+'.db');seed(r,path)
    holder=Holder(r,binary['path'],path,mode);assert holder.ready
    try:
        call(r,path,'unbind');snapshot(path,mode,'held-before-writes')
        call(r,path,'append',count=32);written=snapshot(path,mode,'held-after-32mib-writes');assert written['records']==35
        v=call(r,path,'gc')['value']['result'];assert v['deferred']==(mode!='durable')
        pending=snapshot(path,mode,'held-after-gc',gc=v);assert pending['records']==(3 if mode=='durable' else 35)
        assert holder.send('read')['digest']==digest([0])
    finally:holder.close()
    v=call(r,path,'gc')['value']['result'];assert not v['deferred'];clean=snapshot(path,mode,'released-after-gc',gc=v);assert clean['records']==0
    con=sqlite3.connect(path);start=time.perf_counter_ns();cp=con.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall();elapsed=time.perf_counter_ns()-start;con.close()
    checkpoint=snapshot(path,mode,'after-checkpoint',checkpoint=cp,checkpoint_ns=elapsed);assert checkpoint['sizes']['-wal']==0
    con=sqlite3.connect(path);start=time.perf_counter_ns();con.execute('VACUUM');con.close();elapsed=time.perf_counter_ns()-start
    snapshot(path,mode,'after-explicit-vacuum',vacuum_process_ns=elapsed)
save(out/'result.json',dict(status='pass',host=a.host,binary=binary,rows=rows,
    conclusion='both coarse epochs delay all GC; long SQLite snapshot also delays checkpoint; no bounded disk-space claim without global admission quota; explicit VACUUM is separate from row reclaim'))
print(json.dumps(dict(status='pass',host=a.host,rows=rows)))
