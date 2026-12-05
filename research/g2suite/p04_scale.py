"""Selective original Store reads; verified WSL guest page-cache eviction."""
import argparse,ctypes,hashlib,json,mmap,os,shutil,sqlite3
from pathlib import Path
from runner import Runner
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/'p04-scale-v4';out.mkdir(exist_ok=False);build=json.loads((base/'build-v4/build.json').read_text());proof=json.loads((base/'p04-correctness-v4b/result.json').read_text());assert build['binary']==proof['binary']
for path in [Path(__file__),HERE/'P04-CHUNK-PROTOCOL.md']:shutil.copy2(path,out/path.name)
r=Runner(build['binary']['path'],out/'native');db=out/'chunks.db';rows=[]
def call(action,**kw):
    row=r.call(dict(op='p04',action=action,path=str(db),**kw));rows.append({'action':action,'config':kw,**row});return row
call('seed',count=64)
for block in range(5):
    for indices in [[],[0],[0,31,63],list(range(64))]:
        row=call('read',indices=indices);v=row['value']['result'];assert v['record_reads']==1+len(indices) and v['loaded_payload_bytes']==len(indices)*(1<<20)
cold=[]
if os.name!='nt':
    con=sqlite3.connect(db);con.execute('PRAGMA wal_checkpoint(TRUNCATE)');con.close()
    libc=ctypes.CDLL(None,use_errno=True);libc.mincore.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p];libc.mincore.restype=ctypes.c_int
    def evict(path):
        size=path.stat().st_size
        if not size:return {'file':path.name,'bytes':0,'resident_pages':0}
        with path.open('rb') as f:
            os.fsync(f.fileno());os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
            mm=mmap.mmap(f.fileno(),0,flags=mmap.MAP_PRIVATE,prot=mmap.PROT_READ|mmap.PROT_WRITE)
            ptr=ctypes.addressof(ctypes.c_char.from_buffer(mm));pages=(size+mmap.PAGESIZE-1)//mmap.PAGESIZE;vec=(ctypes.c_ubyte*pages)()
            code=libc.mincore(ptr,size,vec);assert code==0,ctypes.get_errno();resident=sum(x&1 for x in vec);mm.close()
        return {'file':path.name,'bytes':size,'pages':pages,'resident_pages':resident}
    for block in range(5):
        for indices in [[],[0]]:
            receipts=[evict(p) for p in [db,Path(str(db)+'-wal')] if p.exists()]
            qualified=all(x['resident_pages']==0 for x in receipts);r.log({'kind':'guest_cache_eviction','receipts':receipts,'qualified':qualified})
            row=call('read',indices=indices);cold.append({'block':block,'indices':indices,'qualified':qualified,'eviction':receipts,'row_id':row['id']})
result={'status':'pass','host':a.host,'build':build,'rows':rows,'cold':cold,'windows_os_cold':'unqualified' if os.name=='nt' else 'not applicable','guest_cold_scope':'WSL guest page cache only; host VHD and device cache not controlled'}
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({'status':'pass','rows':len(rows),'cold_qualified':sum(x['qualified'] for x in cold)}))
