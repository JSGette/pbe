"""Valid-hash leaf injection: exercise prefix validation through native decode."""
import argparse,hashlib,json,sqlite3,struct,textwrap
from pathlib import Path
from prefixcommon import Campaign,save,ident
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root)
out=base/f'namespace-prefix-{a.host}-corruption';out.mkdir(exist_ok=False);results=[]
s=(Path(__file__).parent.parent/'namespace-layout/qualify.py').read_text();inject_source=textwrap.dedent(s[s.index('    def inject('):s.index('    cap=')])
(out/'injection.py').write_text(inject_source,encoding='utf-8',newline='\n')
long='/'.join(['a']*1024);maxpath='/'.join(['a'*127]*31)+'/'+'a'*128
cases=[
 ('reserved',['a/b','a/CON'],False),('reserved-extension',['a/b','a/con.txt'],False),
 ('reserved-partial',['a/CO','a/CON'],False),('device',['a/b','a/COM9'],False),
 ('empty-middle',['a/b','a//c'],False),('empty-tail',['a/b','a/b/'],False),
 ('dot',['a/b','a/b/.'],False),('dotdot',['a/b','a/b/..'],False),
 ('unicode',['a/b','a/b/é'],False),('backslash',['a/b','a/b\\c'],False),
 ('name129',['a/'+'b'*128,'a/'+'b'*129],False),
 ('depth1025',[long,long+'/b'],False),('bytes4097',[maxpath,maxpath+'b'],False),
 ('reserved-after-deep',[long,long[:-1]+'CON'],False),
 ('valid-partial',['a/CO','a/CONX'],True),('valid-extension',['a/CONX','a/CONX/b'],True),
 ('valid-new-depth',['a/b','a/b/c'],True),('valid-branch',['a/b/c','a/b/d'],True),
 ('valid-boundary1024',[long],True),('valid-boundary4096',[maxpath],True)]
for v in ['n10a','n10p','n11a','n11p']:
 c=Campaign(base,v,f'namespace-prefix-{a.host}-{v}-corruption',a.host)
 scope=dict(c=c,ident=ident,struct=struct,sqlite3=sqlite3,hashlib=hashlib);exec(inject_source,scope);inject=scope['inject']
 for label,paths,valid in cases:
  store=c.out/label;c.ns(store,'init',quota=32<<20)
  data=bytearray(b'\x00'+struct.pack('<H',len(paths)));previous=b''
  for path in paths:
   raw=path.encode();common=next((i for i,(x,y) in enumerate(zip(previous,raw)) if x!=y),min(len(previous),len(raw)))
   tail=raw[common:];data.extend(struct.pack('<HH',common,len(tail)));data.extend(tail);data.extend([1,0,255]);previous=raw
  root=inject(store,'ns-page-fc2048-r64',bytes(data),[])
  snapshot=inject(store,'snapshot',b'namespace/radix-fc-v2/2048/refs64',[root])
  value=c.ns(store,'lookup',expect=0 if valid else 2,snapshot=snapshot.hex(),key='a')
  if valid:assert value['value']['entry'] is None
  results.append(dict(version=v,case=label,expected_accept=valid,row=len(c.rows)-1,status='pass',root=root.hex()))
 save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)))
save(out/'results.json',results);save(out/'complete.json',dict(status='pass',cases=len(results),accepted=sum(r['expected_accept'] for r in results)));print(json.dumps(dict(status='pass',cases=len(results))))
