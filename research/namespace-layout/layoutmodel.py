"""Adapt the independent Python oracle, not the native codec implementation."""
import types
from pathlib import Path
HERE=Path(__file__).parent
def model(version):
    source=(HERE.parent/'namespace/nsmodel.py').read_text();m=types.ModuleType('layout_model_'+version)
    if version in ('n5','n6','n6a'):
        exec(compile(source,'nsmodel.py','exec'),m.__dict__);return m
    cap=128 if version.startswith('n7') else 2048;kind=f'ns-page-fc{cap}';snap=f'namespace/radix-fc-v1/{cap}'
    source=source.replace('len(es)>128',f'len(es)>{cap}').replace('count<=128',f'count<={cap}').replace("'ns-page'",repr(kind)).replace('namespace/radix-v1',snap)
    source=source.replace("data=b'\\0'+struct.pack('<H',len(es))", "data=b'\\0'+struct.pack('<H',len(es));previous=b''")
    old="p=e['path'].encode();data+=struct.pack('<H',len(p))+p+bytes((e['kind'],int(e['executable']),255 if e['blob'] is None else refs.index(bytes.fromhex(e['blob']))))"
    new="p=e['path'].encode();cp=0\n        while cp<min(len(p),len(previous)) and p[cp]==previous[cp]:cp+=1\n        data+=struct.pack('<HH',cp,len(p)-cp)+p[cp:]+bytes((e['kind'],int(e['executable']),255 if e['blob'] is None else refs.index(bytes.fromhex(e['blob']))));previous=p"
    assert old in source;source=source.replace(old,new)
    old="struct.pack('<H',len(prefix))+prefix+bytes([len(slots)])";new="struct.pack('<H',len(prefix))+pack(prefix)+bytes([len(slots)])";assert old in source;source=source.replace(old,new)
    source=source.replace('es=[]\n                for _ in range(n):',"es=[];previous=b''\n                for _ in range(n):")
    old="length=int.from_bytes(data[pos:pos+2],'little');pos+=2;p=data[pos:pos+length].decode('ascii');pos+=length;k,x,r=data[pos:pos+3];pos+=3"
    new="cp,length=struct.unpack('<HH',data[pos:pos+4]);pos+=4;assert cp<=len(previous);previous=previous[:cp]+data[pos:pos+length];p=previous.decode('ascii');pos+=length;k,x,r=data[pos:pos+3];pos+=3"
    assert old in source;source=source.replace(old,new)
    old='prefix=data[pos:pos+n];pos+=n;arity=data[pos]';new='prefix=unpack(data[pos:pos+(n+1)//2],n);pos+=(n+1)//2;arity=data[pos]';assert old in source;source=source.replace(old,new)
    prefix='''def pack(prefix):
    return bytes(((prefix[i]-1)<<4)|((prefix[i+1]-1) if i+1<len(prefix) else 0) for i in range(0,len(prefix),2))
def unpack(data,n):
    result=bytes(x for b in data for x in (1+(b>>4),1+(b&15)))[:n]
    assert len(result)==n and pack(result)==data
    return result
'''
    exec(compile(prefix+source,'layoutmodel-'+version,'exec'),m.__dict__);return m
