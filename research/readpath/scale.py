"""Predeclared lifetime comparison; setup precedes all measurements, hosts serial."""
import argparse,ctypes,hashlib,json,mmap,os,shutil,sqlite3
from pathlib import Path
from common import HERE,Runner,call,seed,digest,identity,save
REPO=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--version',default='rp2');p.add_argument('--proof',default='readpath-proof-v3');p.add_argument('--name',default='readpath-scale-v1');p.add_argument('--modes',nargs='+',default=['durable','epoch']);p.add_argument('--deep-db');p.add_argument('--deep-receipt');a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False)
build=json.loads((base/f'build-{a.version}/build.json').read_text(encoding='utf-8'));proof=json.loads((base/a.proof/'result.json').read_text(encoding='utf-8'))
assert proof['status']=='pass' and proof['binary']==build['binary'];binary=build['binary']
assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest()==binary['sha256']
for path in [Path(__file__),HERE/'common.py',HERE/'EPOCH-PROTOCOL.md',HERE/'SHORT-EPOCH-PROTOCOL.md']:shutil.copy2(path,out/path.name)
save(out/'proof.json',proof);r=Runner(binary['path'],out/'native');fixtures={};rows=[];cold=[]
for name,n in [('small',1),('chunks',64)]:
    db=out/(name+'.db');root,ids=seed(r,db,n)
    fixtures[name]=dict(path=str(db),root=root,context='p04-chunks-v1',label='//:chunks',raw=False,count=n)
# Copy the frozen 100M-unrelated fixture before timings. Never mutate its original.
source_receipt=Path(a.deep_receipt) if a.deep_receipt else REPO/f'research/g2/results/{a.host}-scale-v1/result.json';old=json.loads(source_receipt.read_text(encoding='utf-8'))
src=Path(a.deep_db) if a.deep_db else Path(old['scratch'])/'graph.db';target=out/'deep.db';assert src.exists()
assert not Path(str(src)+'-wal').exists() or Path(str(src)+'-wal').stat().st_size==0
r.log({'kind':'fixture_copy_start','source':str(src),'target':str(target),'bytes':src.stat().st_size})
shutil.copyfile(src,target)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
source_sha=sha(src);assert sha(target)==source_sha
fixture_copy=dict(source=str(src),source_sha256=source_sha,target_initial_sha256=source_sha,bytes=target.stat().st_size,
                  source_receipt_sha256=sha(source_receipt),scope='closed frozen fixture; source unchanged; copied before all timings')
r.log({'kind':'fixture_copy_verified',**fixture_copy});shutil.copy2(source_receipt,out/'deep-source-receipt.json')
call(r,target,'init')
for depth in [1,1000,1000000]:
    old_root=old['roots'][str(depth)];payload=json.dumps(old_root['value'],sort_keys=True,separators=(',',':')).encode()
    assert identity('target',payload,old_root['refs'])==old_root['id']
    con=sqlite3.connect(target);value=con.execute('SELECT data FROM records WHERE id=?',(old_root['id'],)).fetchone()[0];con.close();assert value==payload
    fixtures[f'depth-{depth}']=dict(path=str(target),root=old_root['id'],context=old['context'],label=old_root['value']['label'],raw=True,digest=hashlib.sha256(payload).hexdigest(),depth=depth)
data=dict(status='running',host=a.host,binary=binary,modes=a.modes,fixtures=fixtures,fixture_copy=fixture_copy,rows=rows,cold=cold)
save(out/'result.json',data)
def measure(shape,mode,block,arm,indices=(),iterations=1):
    f=fixtures[shape];kw={k:f[k] for k in ['context','label','raw']}
    row=call(r,Path(f['path']),mode=mode,indices=list(indices),iterations=iterations,**kw)
    samples=row['value']['result']['samples'];assert len(samples)==iterations
    expected=f['digest'] if f['raw'] else digest(indices)
    for v in samples:
        assert v['root']==f['root'] and v['record_reads']==1+len(indices)
        assert v['consumed']['digest']==expected
        access=v['lookup']['sql_access'];assert access['denied']==0
        assert set(access['reads'])<=set(['records','bindings','leases'])
        assert not access['writes'] if mode!='durable' else set(access['writes'])<=set(['leases'])
    item=dict(shape=shape,mode=mode,block=block,arm=arm,indices=list(indices),**row);rows.append(item);save(out/'result.json',data);return item
def order(block):return a.modes[block%len(a.modes):]+a.modes[:block%len(a.modes)]
for shape in fixtures:
    for block in range(5):
        for mode in order(block):measure(shape,mode,block,'repeated',iterations=100)
    print(json.dumps({'shape':shape,'repeated':'pass'}),flush=True)
for block in range(5):
    for indices in [[],[0],[0,31,63],list(range(64))]:
        for mode in order(block):measure('chunks',mode,block,'fresh-chunks',indices=indices)
if os.name!='nt':
    libc=ctypes.CDLL(None,use_errno=True);libc.mincore.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p];libc.mincore.restype=ctypes.c_int
    def evict(path):
        size=path.stat().st_size
        if not size:return dict(file=path.name,bytes=0,resident_pages=0)
        with path.open('rb') as f:
            os.fsync(f.fileno());os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
            mm=mmap.mmap(f.fileno(),0,flags=mmap.MAP_PRIVATE,prot=mmap.PROT_READ|mmap.PROT_WRITE)
            ptr=ctypes.addressof(ctypes.c_char.from_buffer(mm));pages=(size+mmap.PAGESIZE-1)//mmap.PAGESIZE;vec=(ctypes.c_ubyte*pages)()
            assert libc.mincore(ptr,size,vec)==0,ctypes.get_errno();resident=sum(x&1 for x in vec);mm.close()
        return dict(file=path.name,bytes=size,pages=pages,resident_pages=resident)
    for shape in ['small','chunks']:
        db=Path(fixtures[shape]['path'])
        for block in range(5):
            for mode in order(block):
                con=sqlite3.connect(db);checkpoint=con.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall();con.close()
                receipts=[evict(p) for p in [db,Path(str(db)+'-wal')] if p.exists()]
                qualified=all(v['resident_pages']==0 for v in receipts)
                r.log(dict(kind='guest_cache_eviction',qualified=qualified,receipts=receipts,checkpoint=checkpoint))
                item=measure(shape,mode,block,'guest-cold');cold.append(dict(row_id=item['id'],qualified=qualified,receipts=receipts))
data['status']='pass';save(out/'result.json',data)
print(json.dumps(dict(status='pass',host=a.host,rows=len(rows),read_responses=sum(len(x['value']['result']['samples']) for x in rows),cold_qualified=sum(x['qualified'] for x in cold))))
