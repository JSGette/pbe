"""Five serial blocks. Disable polling observer during native timings."""
import argparse,json
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);p.add_argument('--proof',required=True);a=p.parse_args()
proof=json.loads((Path(a.root)/a.proof/'result.json').read_text());assert proof['status']=='pass' and proof['case_count']==19
c=Campaign(a.root,a.version,a.name,a.host);c.monitor=False;assert proof['binary_sha256']==sha(c.binary)
measurements=[];catalogs=[]
def call(path,action,category,q,block,**kw):
    value=c.call(path,action,**kw);row=c.rows[-1]
    if category:measurements.append(dict(category=category,quota_mib=q,block=block,id=row['id']))
    return value
for block in range(5):
    for q in ([16,32,64] if block%2==0 else [64,32,16]):
        path=c.out/f'q{q}-block{block}';n=(q-8)//2
        call(path,'init',None,q,block,quota=q*MiB)
        for i in range(n):call(path,'put','put-1mib',q,block,id=i)
        h=Interactive(c,path,id=0)
        try:
            call(path,'delete',None,q,block,first=0,count=n//2)
            moved=call(path,'relocate','relocate-half',q,block);assert moved['result']['moved']==n//2
            reject=call(path,'put','reject-quota',q,block,id=999,expect=2);assert 'Backpressure: total pack capacity' in reject['value']['error']
            assert call(path,'gc','gc-deferred',q,block)['result']['pinned']
            call(path,'read','read-1mib',q,block,id=n//2)
            assert h.send('read')['sha256']==digest(0)
        finally:h.close()
        gc=call(path,'gc','gc-reclaim',q,block);assert gc['result']['reclaimed_bytes']==n*MiB
        call(path,'put',None,q,block,id=999)
        reserve=Interactive(c,path,'reserve-put',id=1000)
        response=reserve.close(command='cancel');assert response['value']['result']['cancelled']
        measurements.append(dict(category='cancel-reservation',quota_mib=q,block=block,roundtrip_ns=response['elapsed_ns']))
        rows=verify_catalog(path);assert [r['id'] for r in rows]==[*range(n//2,n),999]
        catalogs.append(dict(quota_mib=q,block=block,records=rows))
        save(c.out/'measurements.json',measurements)
result=dict(status='pass',host=a.host,binary_sha256=sha(c.binary),proof=a.proof,blocks=5,rows=len(c.rows),measurements=measurements,catalogs=catalogs,polling_observer=False)
save(c.out/'result.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ['measurements','catalogs']}))
