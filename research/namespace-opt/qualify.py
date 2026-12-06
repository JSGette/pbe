import json,runpy,sys
from pathlib import Path
from optcommon import Campaign,save,ident,HERE,nscommon
from nsmodel import canonical,entry,audit
nscommon.Campaign=Campaign
state=runpy.run_path(str(HERE.parent/'namespace/qualify.py'),run_name='__main__')
c=state['c'];note=state['note'];init=state['init'];verify=state['verify'];cases=state['cases'];(c.out/'complete.json').rename(c.out/'base-complete.json')
path=init('batch-semantics');raw=[dict(path=f'key{i:04}',data=str(i%4)) for i in range(2000)];s=c.ns(path,'seed',entries=raw,head='main');es={e['path']:entry(**e) for e in raw};edits=[dict(path=e,delete=True) for e in list(es)[:1900]]+[dict(path=f'A/insert{i:04}',data=str(i%5)) for i in range(500)]
for e in edits:
    if e.get('delete'):del es[e['path']]
    else:es[e['path']]=entry(e['path'],e['data'])
t=c.ns(path,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=edits);verify(path,t,list(es.values()));note('dense-mixed-delete-insert',operations=len(edits))
small=init('ordered-duplicates');s=c.ns(small,'seed',entries=[dict(path='Case',data='old'),dict(path='keep',data='stable')],head='main')
edits=[dict(path='Case',delete=True),dict(path='case',data='new'),dict(path='fresh',data='1'),dict(path='fresh',delete=True),dict(path='fresh',data='2'),dict(path='fresh',data='3')]
t=c.ns(small,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=edits);verify(small,t,[entry('case','new'),entry('fresh','3'),entry('keep','stable')]);note('within-key-order-case-readd')
for label,edits in [('missing-delete-before-put',[dict(path='absent',delete=True),dict(path='absent',data='x')]),('case-conflict-before-delete',[dict(path='CASE',data='x'),dict(path='case',delete=True)]),('double-delete',[dict(path='case',delete=True),dict(path='case',delete=True)])]:
    c.ns(small,'edit',expect=2,snapshot=t['snapshot'],head='main',generation=2,edits=edits);assert c.ns(small,'head',head='main')['snapshot']==t['snapshot'];note(label)
deep=init('deep-batch',256<<20);s=c.ns(deep,'seed',depth=1024);key='/'.join(['d']*1024)
t=c.ns(deep,'edit',snapshot=s['snapshot'],edits=[dict(path=key,delete=True)]);es=[entry('/'.join(['d']*i),kind=1) for i in range(1,1024)];verify(deep,t,es)
u=c.ns(deep,'edit',snapshot=t['snapshot'],edits=[dict(path=key)]);assert u['snapshot']==s['snapshot'];note('deep-delete-readd-root')
for fault in ['namespace_after_batch','namespace_before_head','namespace_after_head']:
    path=init('bulk-fault-'+fault,512<<20);s=c.ns(path,'seed',count=100000,head='main');edits=[dict(path=f'f{i*10:08}',data='bulk') for i in range(10000)];c.ns(path,'edit',expect=86,fault=fault,snapshot=s['snapshot'],head='main',generation=1,edits=edits);c.ns(path,'inspect');h=c.ns(path,'head',head='main');assert (h['snapshot']!=s['snapshot'])==(fault=='namespace_after_head');proof=audit(path,h['snapshot'],lambda i:entry(f'f{i:08}','bulk' if fault=='namespace_after_head' and i%10==0 else '7\n'));note('bulk-publish-fault',fault=fault,proof=proof)
if c.binary.parent.name=='build-n5':
    path=init('identity');v=c.ns(path,'identity-proof')
    for r in v['cases']:
        data=bytes((i*17+len(r['kind']))%256 for i in range(r['bytes']));refs=[bytes((j*31+i*7)%256 for i in range(32)) for j in range(r['refs'])];assert ident(r['kind'],data,refs).hex()==r['id']
    assert len(v['cases'])==585;note('identity-reference-and-python',identities=len(v['cases']))
save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)));print(json.dumps(dict(status='pass',cases=len(cases),calls=len(c.rows))))
