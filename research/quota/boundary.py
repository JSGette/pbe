"""Focused supplement: exact maintenance ceiling, denied extra generation."""
import argparse,json
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,'q4','quota-boundary-v1',a.host);path=c.out/'exact-ceiling';c.call(path,'init',quota=16*MiB)
for i in range(4):c.call(path,'put',id=i)
h=Interactive(c,path,id=0)
try:
    c.call(path,'delete',first=0,count=2)
    first=c.call(path,'relocate');second=c.call(path,'relocate',steps=1)
    assert first['result']['complete'] and not second['result']['complete']
    finished=c.call(path,'relocate');assert finished['result']['complete'] and finished['result']['moved']==0
    at_limit=inventory(path);assert at_limit['packs']==8*MiB
    rejected=c.call(path,'relocate',expect=2);assert 'Backpressure: total pack capacity' in rejected['value']['error']
    after=inventory(path)
    assert {k:v for k,v in at_limit['files'].items() if k.startswith('pack-')}=={k:v for k,v in after['files'].items() if k.startswith('pack-')}
    assert h.send('read')['sha256']==digest(0);assert c.call(path,'gc')['result']['pinned']
finally:h.close(kill=True)
gc=c.call(path,'gc');assert gc['result']['reclaimed_bytes']==6*MiB
c.call(path,'put',id=999);catalog=verify_catalog(path);assert [r['id'] for r in catalog]==[2,3,999]
result=dict(status='pass',host=a.host,binary_sha256=sha(c.binary),at_limit=at_limit,rejected_after=after,reclaimed=gc['result'],catalog=catalog,calls=len(c.rows))
save(c.out/'result.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ['at_limit','rejected_after','catalog']}))
