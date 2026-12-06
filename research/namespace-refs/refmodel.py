"""Independent Python canonical builder and persisted-tree reference-page audit."""
import struct,sys
from refscommon import ident
import nsmodel as base
import layoutmodel
KIND='ns-page-fc2048-r64';SNAPSHOT=b'namespace/radix-fc-v2/2048/refs64';REF_KIND='ns-refs64-v1'
entry=base.entry;symbols=base.symbols
def pack(prefix):return bytes(((prefix[i]-1)<<4)|((prefix[i+1]-1) if i+1<len(prefix) else 0) for i in range(0,len(prefix),2))
def unpack(data,n):
    result=bytes(x for b in data for x in (1+(b>>4),1+(b&15)))[:n];assert len(result)==n and pack(result)==data;return result
def leaf(es):
    if len(es)>2048:return None
    blobs=sorted({bytes.fromhex(e['blob']) for e in es if e['blob']});indirect=len(blobs)>64
    refs=[ident(REF_KIND,b'',blobs[i:i+64]) for i in range(0,len(blobs),64)] if indirect else blobs
    data=bytes([2 if indirect else 0])+struct.pack('<H',len(es));previous=b''
    if indirect:data+=struct.pack('<H',len(blobs))
    for e in es:
        path=e['path'].encode('ascii');common=0
        while common<min(len(path),len(previous)) and path[common]==previous[common]:common+=1
        slot=65535 if e['blob'] is None else blobs.index(bytes.fromhex(e['blob']))
        data+=struct.pack('<HH',common,len(path)-common)+path[common:]+bytes([e['kind'],int(e['executable'])])
        data+=struct.pack('<H',slot) if indirect else bytes([255 if slot==65535 else slot]);previous=path
    return None if len(data)>32768 else (data,refs)
def canonical(entries):
    keys={e['path']:symbols(e['path']) for e in entries};es=sorted(entries,key=lambda e:keys[e['path']]);assert len({keys[e['path']] for e in es})==len(es)
    work=[('build',es)];done=[]
    while work:
        task=work.pop()
        if task[0]=='build':
            group=task[1];r=leaf(group)
            if r is not None:done.append(ident(KIND,*r));continue
            a,b=keys[group[0]['path']],keys[group[-1]['path']];n=next(i for i,(x,y) in enumerate(zip(a,b)) if x!=y);prefix=a[:n];groups=[]
            for e in group:
                slot=keys[e['path']][n]
                if not groups or groups[-1][0]!=slot:groups.append((slot,[]))
                groups[-1][1].append(e)
            work.append(('join',prefix,[(s,len(g)) for s,g in groups]));work.extend(('build',g) for _,g in reversed(groups))
        else:
            _,prefix,slots=task;refs=done[-len(slots):];del done[-len(slots):]
            data=b'\1'+struct.pack('<H',len(prefix))+pack(prefix)+bytes([len(slots)])+b''.join(bytes([s])+struct.pack('<Q',n) for s,n in slots)
            done.append(ident(KIND,data,refs))
    assert len(done)==1;return dict(root=done[0].hex(),snapshot=ident('snapshot',SNAPSHOT,done).hex())
class Audit(base.Audit):
    def __init__(self,path):super().__init__(path);self.ref_pages=0
    def read(self,key):
        kind,data,refs=super().read(key);assert len(refs)<=64;return kind,data,refs
    def tree(self,snapshot,expected=None):
        kind,data,refs=self.read(bytes.fromhex(snapshot));assert (kind,data,len(refs))==('snapshot',SNAPSHOT,1)
        root=refs[0];stack=[('read',root,b'')];done=[];position=0;seen_blobs=set()
        while stack:
            task=stack.pop()
            if task[0]=='join':
                _,prefix,slots=task;parts=done[-len(slots):];del done[-len(slots):];assert [p[0] for p in parts]==[n for _,n in slots]
                a,b=parts[0][1],parts[-1][2];common=next(i for i,(x,y) in enumerate(zip(a,b)) if x!=y);assert prefix==a[:common]
                count=sum(p[0] for p in parts);es=sum((p[3] for p in parts),[]) if count<=2048 else None
                if es is not None:assert leaf(es) is None,'unnecessary branch'
                done.append((count,a,b,es));continue
            _,key,bound=task;kind,data,links=self.read(key);assert kind==KIND and len(data)<=32768;self.pages+=1
            tag=data[0];n=int.from_bytes(data[1:3],'little');pos=3
            if tag in (0,2):
                assert n<=2048;refs=links
                if tag==2:
                    count=int.from_bytes(data[pos:pos+2],'little');pos+=2;assert 64<count<=n and len(links)==(count+63)//64;refs=[]
                    for i,key in enumerate(links):
                        rk,rd,rr=self.read(key);self.ref_pages+=1;assert rk==REF_KIND and rd==b'' and len(rr)==min(64,count-i*64);refs.extend(rr)
                    assert refs==sorted(set(refs))
                es=[];previous=b''
                for _ in range(n):
                    cp,length=struct.unpack('<HH',data[pos:pos+4]);pos+=4;assert cp<=len(previous);previous=previous[:cp]+data[pos:pos+length];path=previous.decode('ascii');pos+=length;k,x=data[pos:pos+2];pos+=2
                    slot=int.from_bytes(data[pos:pos+(2 if tag==2 else 1)],'little');pos+=2 if tag==2 else 1;absent=slot==(65535 if tag==2 else 255)
                    assert k<=2 and x<=1 and(not x or k==0) and(absent==(k==1));assert path and len(path)<=4096 and len(path.split('/'))<=1024
                    e=dict(path=path,kind=k,executable=bool(x),blob=None if absent else refs[slot].hex());es.append(e);assert symbols(path).startswith(bound)
                    if expected is not None:assert e==expected(position),(position,e,expected(position))
                    position+=1;self.entries+=1
                    if not absent and refs[slot] not in seen_blobs:
                        bk,bd,br=self.read(refs[slot]);assert bk=='blob' and not br and len(bd)<=65536;seen_blobs.add(refs[slot])
                assert pos==len(data) and leaf(es)==(data,links) and all(symbols(a['path'])<symbols(b['path']) for a,b in zip(es,es[1:]))
                done.append((n,symbols(es[0]['path']) if es else b'',symbols(es[-1]['path']) if es else b'',es))
            else:
                assert tag==1;prefix=unpack(data[pos:pos+(n+1)//2],n);pos+=(n+1)//2;arity=data[pos];pos+=1;assert 2<=arity<=17 and arity==len(links) and prefix.startswith(bound)
                slots=[]
                for _ in links:
                    slot=data[pos];count=int.from_bytes(data[pos+1:pos+9],'little');pos+=9;assert slot<=16 and count>0;slots.append((slot,count))
                assert pos==len(data) and [s for s,_ in slots]==sorted(set(s for s,_ in slots))
                stack.append(('join',prefix,slots));stack.extend(('read',key,prefix+bytes([slot])) for (slot,_),key in reversed(list(zip(slots,links))))
        assert len(done)==1 and done[0][0]==position
        return dict(root=root.hex(),entries=position,pages=self.pages,ref_pages=self.ref_pages,verified_records=self.records)
def audit(path,snapshot,expected=None):
    a=Audit(path)
    try:return a.tree(snapshot,expected)
    finally:a.close()
def model(version):
    if version=='n9a':return sys.modules[__name__]
    m=layoutmodel.model(version);m.SNAPSHOT=b'namespace/radix-v1' if version=='n6a' else b'namespace/radix-fc-v1/2048';return m
