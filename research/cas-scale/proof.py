import argparse
from common_scale import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);a=p.parse_args();c=Scale(a.root,a.version,a.name,a.host);cases=[]
def case(name,**kw):cases.append(dict(case=name,**kw));save(c.out/'cases.json',cases);print(name,flush=True)
corpus=c.out/'corpus';c.corpus(corpus,1000100);case('multi-run-canonical-corpus',**verify_corpus(corpus,True))
for fault in ['after_pack_write','after_pack_sync','before_index_commit','after_index_commit','scale_after_fixture_batch']:
    path=c.out/('fixture-'+fault);c.call(path,'init',quota=128*MiB);c.call(path,'scale-seed',corpus=str(corpus),count=10000,fault=fault,expect=86);count=c.call(path)['result']['records'];assert count==(4096 if fault in ['after_index_commit','scale_after_fixture_batch'] else 0)
    v=c.call(path,'scale-seed',corpus=str(corpus),count=10000)['result'];assert v['inventory']==10000;o=queries(corpus,10000,1000,7,c.out/(fault+'.queries'));verify_read(c.call(path,'scale-read',queries=str(c.out/(fault+'.queries')))['result'],o);case('fixture-recovery-'+fault,catalog=verify_catalog(path))
for fault in ['scale_after_seed_batch','scale_during_reap']:
    path=c.out/fault;c.call(path,'init',quota=128*MiB);o=c.seal(path,'chain',3000)
    if fault=='scale_during_reap':c.call(path,'build',context=o['context']);c.call(path,'unbind',context=o['context'])
    c.call(path,'build',context=o['context'],fault=fault,expect=86);c.call(path,'exact',context=o['context'],expect=2);v=c.call(path,'build',context=o['context'])['result'];assert v['root']==o['root'];case(fault,catalog=verify_catalog(path))
for shape in ['chain','fanout','fanin','stream','hot']:
    path=c.out/shape;c.call(path,'init',quota=128*MiB);o=c.seal(path,shape,3000);v=c.call(path,'build',context=o['context'],requests=64,quantum=1024)['result'];assert v['value']==o['value'] and v['root']==o['root'];expected=3000 if shape=='chain' else 3001 if shape in ['fanout','stream'] else 3002;assert v['eval']['executed']==expected;case('streamed-'+shape,catalog=verify_catalog(path))
for fault in ['scale_gc_reset','scale_gc_mark','scale_gc_sweep','scale_gc_finish']:
    path=c.out/fault;c.call(path,'init',quota=128*MiB);c.call(path,'scale-seed',corpus=str(corpus),count=10000);o=c.seal(path,'chain',100);c.call(path,'build',context=o['context']);closure=c.call(path,'scale-closure',count=3000)['result'];last=b''
    for i in range(3000):last=ident('scale-link',i.to_bytes(8,'little'),[] if i==0 else [last])
    assert closure['root']==last.hex()
    if fault=='scale_gc_reset':
        with sqlite3.connect(path/'index.db') as db:db.execute('INSERT INTO cas_live SELECT k,0 FROM cas_records LIMIT 3000')
    c.call(path,'logical-gc',fault=fault,expect=86);v=c.call(path,'exact',context=o['context'])['result'];assert v['root']==o['root'];c.call(path,'logical-gc');assert verify_catalog(path)['records']==3004;c.call(path,'unbind',context=closure['context'],label=closure['label']);assert c.call(path,'logical-gc')['result']['removed']==3000;assert verify_catalog(path)['records']==4;case('bounded-gc-recovery-'+fault)
save(c.out/'summary.json',dict(status='pass',host=a.host,version=a.version,cases=len(cases),calls=len(c.rows)));print('pass',len(cases))
