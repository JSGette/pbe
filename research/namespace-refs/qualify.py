import json,sqlite3,struct,hashlib,sys
from pathlib import Path
from refscommon import Campaign,save,ident
from refmodel import model
HERE=Path(__file__).parent
base=HERE.parent/'namespace-layout/qualify.py';source=base.read_text()
source=source.replace('from layoutcommon import Campaign,save,ident','from refscommon import Campaign,save,ident').replace('from layoutmodel import model','from refmodel import model')
source=source.replace("f'namespace/radix-fc-v1/{cap}'.encode()",'oracle.SNAPSHOT')
scope={'__name__':'__main__','__file__':str(base)};exec(compile(source,str(base),'exec'),scope)
c=scope['c'];a=scope['a'];note=scope['note'];init=scope['init'];verify=scope['verify'];cases=scope['cases'];oracle=scope['oracle'];entry=oracle.entry;audit=oracle.audit
(c.out/'complete.json').rename(c.out/'layout-complete.json');(c.out/'adapted-layout-qualification.py').write_text(source,encoding='utf-8',newline='\n')
def raw_entries(n):return [dict(path=f'u{i:05}',data=f'unique-{i}') for i in range(n)]
for count in [63,127,128,129,2047,2048,2049,4096]:
    raw=raw_entries(count);path=init('indirect-boundary-'+str(count));s=c.ns(path,'seed',entries=raw,head='main');verify(path,s,[entry(**e) for e in raw])
    key=raw[-1]['path'];t=c.ns(path,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path=key,data='changed')]);verify(path,t,[entry(e['path'],'changed' if e['path']==key else e['data']) for e in raw])
    u=c.ns(path,'edit',snapshot=t['snapshot'],head='main',generation=2,edits=[raw[-1]]);assert u['snapshot']==s['snapshot'];note('indirect-ref-count-edit-revert',count=count)

raw=raw_entries(65);path=init('indirect-gc');s=c.ns(path,'seed',entries=raw,head='main');reader=oracle.Audit(path);kind,data,oldlinks=reader.read(bytes.fromhex(s['root']));reader.close()
if a.version=='n9a':assert data[0]==2 and len(oldlinks)==2
t=c.ns(path,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path=e['path'],data='shared') for e in raw]);verify(path,t,[entry(e['path'],'shared') for e in raw]);c.ns(path,'logical-gc');verify(path,s,[entry(**e) for e in raw])
if a.version=='n9a':
    db=sqlite3.connect(path/'index.db')
    for ref in oldlinks:assert db.execute('SELECT v FROM cas_records WHERE k=?',(ref,)).fetchone() is not None
    db.close()
c.ns(path,'unbind',snapshot=s['snapshot']);removed=c.ns(path,'logical-gc');c.ns(path,'relocate');c.ns(path,'gc');verify(path,t,[entry(e['path'],'shared') for e in raw]);c.ns(path,'lookup',expect=2,snapshot=s['snapshot'],key=raw[0]['path'])
if a.version=='n9a':
    db=sqlite3.connect(path/'index.db')
    for ref in oldlinks:assert db.execute('SELECT v FROM cas_records WHERE k=?',(ref,)).fetchone() is None
    db.close()
note('indirect-to-direct-live-old-root-gc-relocation',removed=removed)

path=c.out/'indirect-actions';c.call(path,'init',quota=128<<20);plan=dict(nodes=[dict(id='leaf',sources=['u00064'],deps=[],flavor='leaf'),dict(id='root',sources=[],deps=['leaf'],flavor='root')],roots=['root'])
raw=[dict(path=f'u{i:05}',data=f'{i+7}\n') for i in range(65)]+[dict(path='plan.json',data=json.dumps(plan,sort_keys=True,separators=(',',':')))]
s=c.ns(path,'seed',entries=raw);ctx=c.call(path,'seal',snapshot=s['snapshot'])['result']['context'];built=c.call(path,'build',context=ctx)['result'];exact=c.call(path,'exact',context=ctx)['result'];assert exact['roots']==built['roots'] and not exact['scheduler_entered']
t=c.ns(path,'edit',snapshot=s['snapshot'],edits=[dict(path='u00064',data='999\n')]);ctx2=c.call(path,'seal',snapshot=t['snapshot'])['result']['context'];built2=c.call(path,'build',context=ctx2)['result'];assert built2['roots']!=built['roots'];assert c.call(path,'exact',context=ctx)['result']['roots']==built['roots'];note('indirect-source-action-and-old-AC')

for fault,newhead in [('namespace_before_head',False),('after_pack_write',False),('after_pack_sync',False),('before_index_commit',False),('after_index_commit',True),('namespace_after_head',True)]:
    path=init('indirect-fault-'+fault);raw=raw_entries(65);s=c.ns(path,'seed',entries=raw,head='main');c.ns(path,'edit',expect=86,fault=fault,snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path='u00064',data='changed')]);c.ns(path,'inspect');h=c.ns(path,'head',head='main');assert (h['snapshot']!=s['snapshot'])==newhead and h['generation']==(2 if newhead else 1)
    audit(path,s['snapshot'],[entry(**e) for e in raw].__getitem__);audit(path,h['snapshot'],[entry(e['path'],'changed' if newhead and e['path']=='u00064' else e['data']) for e in raw].__getitem__);note('indirect-crash-publication',fault=fault,new_head=newhead)

if a.version=='n9a':
    inject=scope['inject']
    for mode in ['missing','wrong-kind','short-chunk','chunk-order','duplicate-ref','extra-chunk','unused-ref','bad-index','chunk-payload','small-indirect']:
        path=init('refs-corrupt-'+mode);raw=raw_entries(65);s=c.ns(path,'seed',entries=raw);reader=oracle.Audit(path);kind,data,links=reader.read(bytes.fromhex(s['root']));chunks=[reader.read(key) for key in links];reader.close();assert data[0]==2
        if mode=='missing':
            db=sqlite3.connect(path/'index.db');db.execute('DELETE FROM cas_records WHERE k=?',(links[0],));db.commit();db.close();c.runner.log(dict(kind='intentional-missing-ref-chunk',path=str(path),key=links[0].hex()));snapshot=s['snapshot']
        else:
            rk,rd,rr=chunks[0]
            if mode=='wrong-kind':links[0]=inject(path,'blob',b'wrong',[])
            elif mode=='short-chunk':links[0]=inject(path,rk,rd,rr[:-1])
            elif mode=='chunk-order':links[0]=inject(path,rk,rd,list(reversed(rr)))
            elif mode=='duplicate-ref':links[1]=inject(path,rk,b'',[rr[-1]])
            elif mode=='extra-chunk':links.append(links[0])
            elif mode=='chunk-payload':links[0]=inject(path,rk,b'nonempty',rr)
            elif mode=='small-indirect':data=data[:3]+struct.pack('<H',64)+data[5:]
            elif mode=='bad-index':
                _,length=struct.unpack('<HH',data[5:9]);offset=9+length+2;data=data[:offset]+struct.pack('<H',65534)+data[offset+2:]
            elif mode=='unused-ref':
                extra=inject(path,'blob',b'unused',[]);refs=sorted([*chunks[0][2],*chunks[1][2],extra]);links=[inject(path,rk,b'',refs[i:i+64]) for i in range(0,len(refs),64)];data=data[:3]+struct.pack('<H',66)+data[5:]
            root=inject(path,kind,data,links);snapshot=inject(path,'snapshot',oracle.SNAPSHOT,[root]).hex()
        c.ns(path,'lookup',expect=2,snapshot=snapshot,key=raw[0]['path']);note('reference-page-corruption-rejected',mode=mode)

save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)));print(json.dumps(dict(status='pass',cases=len(cases),calls=len(c.rows))))
