import argparse,json,sys,struct,hashlib,sqlite3
from pathlib import Path
from layoutcommon import Campaign,save,ident
import nscommon
from layoutmodel import model
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args()
oracle=model(a.version);sys.modules['nsmodel']=oracle;nscommon.Campaign=Campaign
base=Path(__file__).parent.parent/'namespace/qualify.py';source=base.read_text()
source=source.replace("fault='namespace_after_batch',count=100000,", "fault='namespace_after_batch',count=1000000,")
source=source.replace("expect=2,count=1000000,head='main'", "expect=2,count=10000000,head='main'")
scope={'__name__':'__main__','__file__':str(base)};exec(compile(source,str(base),'exec'),scope)
c=scope['c'];note=scope['note'];init=scope['init'];verify=scope['verify'];cases=scope['cases'];entry=oracle.entry;audit=oracle.audit
(c.out/'complete.json').rename(c.out/'base-complete.json');(c.out/'adapted-base-qualification.py').write_text(source,encoding='utf-8',newline='\n')
save(c.out/'adaptations.json',dict(reason='Compressed pages must still cross actual flush/quota boundary; same adaptation for all three candidates',intermediate_fault_count=1000000,quota_rejection_count=10000000))
for count in [127,128,129,2047,2048,2049]:
    raw=[dict(path=f'X{i:05}',data=str(i%4)) for i in range(count)];s=c.ns(store:=init('count-'+str(count)),'seed',entries=raw);verify(store,s,[entry(**e) for e in raw]);note('front-code-count',count=count)
for count in [64,65]:
    raw=[dict(path=('ABC' if i%2 else 'abc')+f'{i:04}',data=str(i)) for i in range(count)];s=c.ns(store:=init('refs-'+str(count)),'seed',entries=raw);verify(store,s,[entry(**e) for e in raw]);note('unique-ref-boundary',count=count)
raw=[dict(path=('q'*127+'/')*31+'r'*124+f'{i:04}',data='long') for i in range(129)];store=init('long');s=c.ns(store,'seed',entries=raw);verify(store,s,[entry(**e) for e in raw]);c.ns(store,'edit',expect=2,snapshot=s['snapshot'],edits=[dict(path=raw[0]['path']+'x',data='bad')]);note('4096-byte-path-and-reject4097')
for unique in [False,True]:
    store=init('ladder-'+str(unique));s=c.ns(store,'seed',ladder=True,depth=1024,unique=unique,head='main');es=[]
    for i in range(1,1024):
        path='/'.join(['d']*i);es.extend([entry(path,kind=1),entry(path+'/f',f'ladder-{i if unique else i%4}')])
    verify(store,s,es);key='/'.join(['d']*1023)+'/f';t=c.ns(store,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path=key,data='changed')]);es=[entry(key,'changed') if e['path']==key else e for e in es];verify(store,t,es)
    u=c.ns(store,'edit',snapshot=t['snapshot'],head='main',generation=2,edits=[dict(path=key,delete=True),dict(path=key,data=f'ladder-{1023 if unique else 3}')]);assert u['snapshot']==s['snapshot'];note('ladder-edit-delete-readd',unique=unique,stats=t['stats'])
for fault in ['namespace_after_batch','namespace_before_head','namespace_after_head']:
    store=init('bulk-'+fault,512<<20);s=c.ns(store,'seed',count=1000000,head='main');edits=[dict(path=f'f{i*100:08}',data='bulk') for i in range(10000)];c.ns(store,'edit',expect=86,fault=fault,snapshot=s['snapshot'],head='main',generation=1,edits=edits);c.ns(store,'inspect');h=c.ns(store,'head',head='main');assert (h['snapshot']!=s['snapshot'])==(fault=='namespace_after_head');proof=audit(store,h['snapshot'],lambda i:entry(f'f{i:08}','bulk' if fault=='namespace_after_head' and i%100==0 else '7\n'));note('bulk-publish-fault',fault=fault,proof=proof)
if a.version!='n6a':
    def inject(store,kind,data,refs):
        # Exact record envelope, valid content hashes; malformed only at codec layer.
        key=ident(kind,data,refs);k=kind.encode();encoded=b'PBC1'+bytes([len(k)])+struct.pack('<QI',len(data),len(refs))+k+data+b''.join(refs)
        db=sqlite3.connect(store/'index.db');pack=store/'pack-00000000.dat'
        with pack.open('ab') as f:off=f.tell();f.write(encoded)
        loc=struct.pack('<IQI',0,off,len(encoded))+hashlib.sha256(encoded).digest();db.execute('INSERT INTO cas_records(k,v) VALUES(?,?)',(key,loc))
        for i,ref in enumerate(refs):db.execute('INSERT INTO cas_edges(k,v) VALUES(?,?)',(key+i.to_bytes(8,'big'),ref))
        db.commit();db.close();c.runner.log(dict(kind='valid-hash-codec-injection',path=str(store),record_kind=kind,id=key.hex(),data_hex=data.hex(),refs=[r.hex() for r in refs]));return key
    cap=128 if a.version.startswith('n7') else 2048
    for mode in ['invalid-common','nonmaximal-common','packed-padding']:
        store=init('codec-'+mode);raw=[dict(path='aa',data='same'),dict(path='ab',data='same')] if mode!='packed-padding' else [dict(path=f'a{i:04}',data='same') for i in range(cap+1)]
        s=c.ns(store,'seed',entries=raw);reader=oracle.Audit(store);kind,data,refs=reader.read(bytes.fromhex(s['root']));reader.close()
        if mode=='invalid-common':data=data[:3]+struct.pack('<H',1)+data[5:]
        elif mode=='nonmaximal-common':data=data[:12]+struct.pack('<HH',0,2)+b'ab'+data[-3:]
        else:
            n=int.from_bytes(data[1:3],'little');assert data[0]==1 and n%2==1;d=bytearray(data);d[3+n//2]|=1;data=bytes(d)
        root=inject(store,kind,data,refs);snapshot=inject(store,'snapshot',f'namespace/radix-fc-v1/{cap}'.encode(),[root]);c.ns(store,'lookup',expect=2,snapshot=snapshot.hex(),key=raw[0]['path']);note('valid-hash-malformed-codec',mode=mode)
save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)));print(json.dumps(dict(status='pass',cases=len(cases),calls=len(c.rows))))
