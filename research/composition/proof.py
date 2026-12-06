import argparse
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);cases=[];holders=[]
def case(name,**kw):cases.append(dict(case=name,**kw));save(c.out/'cases.json',cases);print(name,flush=True)
def fresh(name,q=128):
    path=c.out/name;c.call(path,'init',quota=q*MiB);return path
def seal(path,shape='chain',count=1000,base=7):
    f=c.out/'input.txt';f.write_bytes(f'{base}\n'.encode());v=c.call(path,'seal',source=str(f),shape=shape,count=count)['result'];f.unlink();expected=oracle(shape,count,base)
    assert all(v[k]==expected[k] for k in ('context','plan','source'));return expected
def exact(path,o):
    v=c.call(path,'exact',context=o['context'])['result'];assert v['value']==o['value'] and v['root']==o['root'] and not v['evaluator_entered']
    assert set(v['sql_access'])=={'cas_records','cas_bindings'};return v
try:
    for shape in ['chain','fanout','hot','branch','failure']:
        for requests in [1,64]:
            path=fresh(f'{shape}-{requests}');o=seal(path,shape,300);v=c.call(path,'build',context=o['context'],requests=requests)['result'];assert v['published']==(shape!='failure')
            if shape!='failure':assert v['value']==o['value'];exact(path,o)
            else:c.call(path,'exact',context=o['context'],expect=2)
            case('sealed-'+shape,requests=requests,oracle=o,catalog=verify_catalog(path))
    for all_ in [False,True]:
        path=fresh('cancel-'+str(all_));o=seal(path,count=1000);v=c.call(path,'build',context=o['context'],requests=64,cancel_at=32,cancel_all=all_)['result'];assert v['published']!=all_
        if all_:assert v['eval']['epoch_fenced'] and v['eval']['late_completion_rejected'];c.call(path,'exact',context=o['context'],expect=2)
        else:exact(path,o);assert sum(r['active'] for r in v['eval']['roots'])==63
        case('cancel-all' if all_ else 'cancel-one',catalog=verify_catalog(path))
    for fault in ['composition_after_seed','composition_after_eval','after_pack_write','after_pack_sync','before_index_commit','after_index_commit']:
        path=fresh('fault-'+fault);o=seal(path,count=300);c.call(path,'build',context=o['context'],fault=fault,expect=86)
        recover=c.call(path);committed=fault=='after_index_commit';c.call(path,'exact',context=o['context'],expect=0 if committed else 2)
        v=c.call(path,'build',context=o['context'])['result'];assert v['hit']==committed;exact(path,o)
        case('publication-'+fault,recovery=recover['recovery'],catalog=verify_catalog(path))
    path=fresh('readers');o=seal(path);c.call(path,'build',context=o['context']);h1=Interactive(c,path,o['context']);h2=Interactive(c,path,o['context']);holders.extend([h1,h2])
    c.call(path,'revoke',context=o['context']);c.call(path,'exact',context=o['context'],expect=2)
    assert c.call(path,'logical-gc')['result']['deferred_pinned'];c.call(path,'unbind',context=o['context'])
    c.call(path,'relocate');assert c.call(path,'gc')['result']['pinned']
    for h in [h1,h2]:assert h.send('read')['root']==o['root']
    h1.close();assert c.call(path,'logical-gc')['result']['deferred_pinned'];assert h2.send('read')['value']==o['value'];h2.close(kill=True)
    assert c.call(path,'logical-gc')['result']['removed']==1;assert verify_catalog(path)['records']==3
    c.call(path,'unbind',context=o['context'],label='//:context');assert c.call(path,'logical-gc')['result']['removed']==3;c.call(path,'relocate');c.call(path,'gc');assert verify_catalog(path)['records']==0
    case('two-readers-revoke-unbind-closure-and-death')
    path=fresh('revoked-closure');o=seal(path);c.call(path,'build',context=o['context']);c.call(path,'revoke',context=o['context']);c.call(path,'unbind',context=o['context'],label='//:context');assert c.call(path,'logical-gc')['result']['removed']==0;assert verify_catalog(path)['records']==4
    case('revoked-binding-retains-transitive-closure')
    for fault in ['quota_after_relocation_start','quota_during_relocation']:
        path=fresh('move-'+fault);o=seal(path);c.call(path,'build',context=o['context']);c.call(path,'relocate',fault=fault,expect=86);c.call(path);exact(path,o);assert c.call(path,'relocate')['result']['complete'];c.call(path,'gc');exact(path,o);case('resume-'+fault,catalog=verify_catalog(path))
    for attack in ['context','type','corrupt','missing']:
        path=fresh('negative-'+attack);o=seal(path);c.call(path,'build',context=o['context']);db=sqlite3.connect(path/'index.db')
        if attack=='context':ctx='00'*32
        else:
            ctx=o['context'];root=bytes.fromhex(o['root'])
            if attack=='type':db.execute('UPDATE cas_bindings SET v=? WHERE k=?',(b'\1'+bytes.fromhex(ctx),binding(ctx)))
            elif attack=='missing':db.execute('DELETE FROM cas_records WHERE k=?',(root,))
            else:
                loc=db.execute('SELECT v FROM cas_records WHERE k=?',(root,)).fetchone()[0];gen=int.from_bytes(loc[:4],'little');off=int.from_bytes(loc[4:12],'little')
                with (path/f'pack-{gen:08}.dat').open('r+b') as f:f.seek(off);f.write(b'X');f.flush();os.fsync(f.fileno())
        db.commit();db.close();v=c.call(path,'exact',context=ctx,expect=2);case('reject-'+attack,error=v['value']['error'])
    path=fresh('metadata-full',32);o=seal(path,count=100000);v=c.call(path,'build',context=o['context'],expect=2);assert 'full' in v['value']['error'].lower();c.call(path,'exact',context=o['context'],expect=2)
    small=seal(path,count=100);c.call(path,'build',context=small['context']);exact(path,small);case('shared-arena-full-then-small-retry',error=v['value']['error'],catalog=verify_catalog(path))
    for q in [32,128,512]:
        for count in [1000,10000]:
            path=fresh(f'scale-{q}-{count}',q);o=seal(path,count=count);v=c.call(path,'build',context=o['context']);exact(path,o);case('demand-scale',quota_mib=q,count=count,oracle=o,catalog=verify_catalog(path))
    path=fresh('inventory-100k',512);c.call(path,'seed',count=100000);o=seal(path,count=1000);c.call(path,'build',context=o['context']);exact(path,o);case('canonical-inventory-100k',oracle=o,catalog=verify_catalog(path))
    save(c.out/'summary.json',dict(status='pass',cases=len(cases),calls=len(c.rows),max_observed_file_bytes=max(v['total'] for r in c.rows for v in [r['after'],*r['length_observations']])) )
finally:
    for h in holders:
        if h.p.poll() is None:h.close(kill=True)
