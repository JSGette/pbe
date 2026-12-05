"""Independent pack oracle and dual native adapter crash/lifecycle corpus."""
import argparse,hashlib,json,os,shutil,sys
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);a=p.parse_args()
base=Path(a.root).resolve();out=base/a.name;out.mkdir(exist_ok=False)
build=json.loads((base/f'build-{a.version}/build.json').read_text());exe=Path(build['binary']['path']);assert hashlib.sha256(exe.read_bytes()).hexdigest()==build['binary']['sha256']
r=Runner(exe,out/'native');cases=[]
def canonical(i,size=32,version=0):return i.to_bytes(8,'little')+version.to_bytes(8,'little')+bytes((i*37+j+version*11)%251 for j in range(max(32,size)-16))
def call(kind,path,op,**kw):return r.call(dict(backend=kind,path=str(path),op=op,**kw))
for kind in ['sqlite','rocks']:
    path=out/f'{kind}-ordinary'
    call(kind,path,'ingest',count=513,batch=128)
    assert (path/'pack-00000000.dat').read_bytes()==b''.join(canonical(i) for i in range(513))
    call(kind,path,'read',count=513,inventory=513,distribution='sequential')
    call(kind,path,'cursor',count=513,batch=7)
    call(kind,path,'waits',count=13,fanout=128)
    call(kind,path,'ingest',start=0,count=513,batch=128,version=1)
    call(kind,path,'read',count=513,inventory=513,version=1,distribution='sequential')
    call(kind,path,'relocate')
    assert (path/'pack-00000001.dat').read_bytes()==b''.join(canonical(i,version=1) for i in range(513))
    gc=call(kind,path,'gc');assert gc['value']['result']['details']['removed']==1
    call(kind,path,'compact');call(kind,path,'read',count=513,inventory=513,version=1,distribution='sequential')
    call(kind,path,'delete',start=100,count=101)
    cases.append({'backend':kind,'case':'lifecycle-pack-oracle','pass':True})
    for point,present in [('after_pack_write',False),('after_pack_sync',False),('before_index_commit',False),('after_index_commit',True)]:
        path=out/f'{kind}-{point}'
        call(kind,path,'inspect')
        r.call(dict(backend=kind,path=str(path),op='atomic',start=17),env={'PBE_FAULT':point},expect=86)
        checked=call(kind,path,'check-atomic',start=17)
        assert checked['value']['result']['details']['present']==present
        if not present:call(kind,path,'atomic',start=17)
        checked=call(kind,path,'check-atomic',start=17);assert checked['value']['result']['details']['present']
        cases.append({'backend':kind,'case':point,'pass':True})
    path=out/f'{kind}-quota'
    row=r.call(dict(backend=kind,path=str(path),op='atomic',start=1,quota=31),expect=2)
    assert 'quota' in row['value']['error'];assert not call(kind,path,'check-atomic',start=1)['value']['result']['details']['present']
    cases.append({'backend':kind,'case':'pack-quota-before-publication','pass':True})
    path=out/f'{kind}-corrupt';call(kind,path,'atomic',start=0)
    with (path/'pack-00000000.dat').open('r+b') as f:f.seek(5);f.write(b'\xff');f.flush();os.fsync(f.fileno())
    r.log({'kind':'fault','case':'corrupt-pack-byte','path':str(path),'offset':5})
    row=r.call(dict(backend=kind,path=str(path),op='read',count=1,inventory=1),expect=2);assert 'checksum' in row['value']['error']
    cases.append({'backend':kind,'case':'corrupt-pack','pass':True})
    path=out/f'{kind}-missing';call(kind,path,'atomic',start=0)
    (path/'pack-00000000.dat').rename(path/'quarantined.dat');r.log({'kind':'fault','case':'missing-pack','path':str(path)})
    row=r.call(dict(backend=kind,path=str(path),op='read',count=1,inventory=1),expect=2);assert 'pack bounds' in row['value']['error']
    cases.append({'backend':kind,'case':'missing-pack-fail-closed','pass':True})
    path=out/f'{kind}-relocation-crash';call(kind,path,'ingest',count=513,batch=128)
    r.call(dict(backend=kind,path=str(path),op='relocate'),env={'PBE_FAULT':'during_relocation'},expect=86)
    call(kind,path,'read',count=513,inventory=513,distribution='sequential')
    call(kind,path,'relocate');call(kind,path,'gc');call(kind,path,'read',count=513,inventory=513,distribution='sequential')
    cases.append({'backend':kind,'case':'relocation-crash-retry','pass':True})
receipt={'status':'pass','binary':build['binary'],'cases':cases,'count':len(cases),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(out/'result.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt))
