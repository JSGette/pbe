"""Independent codec/root oracle and streaming audit of every persisted entry."""
import hashlib,sqlite3,struct
from nscommon import ident
def symbols(path):
    return bytes(x for b in path.lower().encode('ascii') for x in (1+(b>>4),1+(b&15)))+b'\0'
def entry(path,data='7\n',kind=0,executable=False):
    return dict(path=path,kind=kind,executable=executable,blob=None if kind==1 else ident('blob',data.encode()).hex())
def leaf(es):
    refs=sorted({bytes.fromhex(e['blob']) for e in es if e['blob']})
    if len(es)>128 or len(refs)>64:return None
    data=b'\0'+struct.pack('<H',len(es))
    for e in es:
        p=e['path'].encode();data+=struct.pack('<H',len(p))+p+bytes((e['kind'],int(e['executable']),255 if e['blob'] is None else refs.index(bytes.fromhex(e['blob']))))
    return None if len(data)>32768 else (data,refs)
def canonical(entries):
    keys={e['path']:symbols(e['path']) for e in entries}
    es=sorted(entries,key=lambda e:keys[e['path']]);assert len({keys[e['path']] for e in es})==len(es)
    work=[('build',es)];done=[]
    while work:
        task=work.pop()
        if task[0]=='build':
            group=task[1];r=leaf(group)
            if r is not None:done.append(ident('ns-page',*r));continue
            a,b=keys[group[0]['path']],keys[group[-1]['path']];n=next(i for i,(x,y) in enumerate(zip(a,b)) if x!=y);prefix=a[:n]
            groups=[]
            for e in group:
                slot=keys[e['path']][n]
                if not groups or groups[-1][0]!=slot:groups.append((slot,[]))
                groups[-1][1].append(e)
            work.append(('join',prefix,[(s,len(g)) for s,g in groups]));work.extend(('build',g) for _,g in reversed(groups))
        else:
            _,prefix,slots=task;refs=done[-len(slots):];del done[-len(slots):]
            data=b'\1'+struct.pack('<H',len(prefix))+prefix+bytes([len(slots)])+b''.join(bytes([s])+struct.pack('<Q',n) for s,n in slots)
            done.append(ident('ns-page',data,refs))
    assert len(done)==1;return dict(root=done[0].hex(),snapshot=ident('snapshot',b'namespace/radix-v1',done).hex())
class Audit:
    def __init__(self,path):self.path=path;self.db=sqlite3.connect(path/'index.db');self.packs={};self.records=0;self.pages=0;self.entries=0
    def read(self,key):
        row=self.db.execute('SELECT v FROM cas_records WHERE k=?',(key,)).fetchone();assert row is not None,key.hex();loc=row[0];assert len(loc)==48
        gen,off,length=struct.unpack('<IQI',loc[:16]);f=self.packs.get(gen)
        if f is None:f=self.packs[gen]=(self.path/f'pack-{gen:08}.dat').open('rb')
        f.seek(off);v=f.read(length);assert hashlib.sha256(v).digest()==loc[16:] and v[:4]==b'PBC1'
        k=v[4];d,r=struct.unpack('<QI',v[5:17]);assert len(v)==17+k+d+32*r
        kind=v[17:17+k].decode();data=v[17+k:17+k+d];refs=[v[x:x+32] for x in range(17+k+d,len(v),32)];assert ident(kind,data,refs)==key
        self.records+=1;return kind,data,refs
    def tree(self,snapshot,expected=None):
        kind,data,refs=self.read(bytes.fromhex(snapshot));assert (kind,data,len(refs))==('snapshot',b'namespace/radix-v1',1)
        root=refs[0];stack=[('read',root,b'')];done=[];position=0;seen_blobs=set()
        while stack:
            task=stack.pop()
            if task[0]=='join':
                _,prefix,slots=task;parts=done[-len(slots):];del done[-len(slots):]
                assert [p[0] for p in parts]==[n for _,n in slots]
                a,b=parts[0][1],parts[-1][2];common=next(i for i,(x,y) in enumerate(zip(a,b)) if x!=y);assert prefix==a[:common]
                count=sum(p[0] for p in parts);es=sum((p[3] for p in parts),[]) if count<=128 else None
                if es is not None:assert leaf(es) is None,'unnecessary branch'
                done.append((count,a,b,es));continue
            _,key,bound=task;kind,data,refs=self.read(key);assert kind=='ns-page';self.pages+=1
            tag=data[0];n=int.from_bytes(data[1:3],'little');pos=3
            if tag==0:
                es=[]
                for _ in range(n):
                    length=int.from_bytes(data[pos:pos+2],'little');pos+=2;p=data[pos:pos+length].decode('ascii');pos+=length;k,x,r=data[pos:pos+3];pos+=3
                    assert k<=2 and x<=1 and (not x or k==0) and ((r==255)==(k==1));assert p and len(p)<=4096 and len(p.split('/'))<=1024
                    e=dict(path=p,kind=k,executable=bool(x),blob=None if r==255 else refs[r].hex());es.append(e);assert symbols(p).startswith(bound)
                    if expected is not None:assert e==expected(position),(position,e,expected(position))
                    position+=1;self.entries+=1
                    if r!=255 and refs[r] not in seen_blobs:
                        bk,bd,br=self.read(refs[r]);assert bk=='blob' and not br and len(bd)<=65536;seen_blobs.add(refs[r])
                assert pos==len(data) and leaf(es)==(data,refs) and all(symbols(a['path'])<symbols(b['path']) for a,b in zip(es,es[1:]))
                done.append((n,symbols(es[0]['path']) if es else b'',symbols(es[-1]['path']) if es else b'',es))
            else:
                assert tag==1;prefix=data[pos:pos+n];pos+=n;arity=data[pos];pos+=1;assert 2<=arity<=17 and arity==len(refs) and all(1<=x<=16 for x in prefix) and prefix.startswith(bound)
                slots=[]
                for _ in refs:s=data[pos];count=int.from_bytes(data[pos+1:pos+9],'little');pos+=9;assert s<=16 and count>0;slots.append((s,count))
                assert pos==len(data) and [s for s,_ in slots]==sorted(set(s for s,_ in slots))
                stack.append(('join',prefix,slots));stack.extend(('read',key,prefix+bytes([slot])) for (slot,_),key in reversed(list(zip(slots,refs))))
        assert len(done)==1 and done[0][0]==position
        return dict(root=root.hex(),entries=position,pages=self.pages,verified_records=self.records)
    def close(self):
        self.db.close()
        for f in self.packs.values():f.close()
def audit(path,snapshot,expected=None):
    a=Audit(path)
    try:return a.tree(snapshot,expected)
    finally:a.close()
