import argparse
from fixtures import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);cases=[]
def case(name,**kw):cases.append(dict(case=name,**kw));save(c.out/'cases.json',cases);print(name,flush=True)
def build(path,o,**kw):return c.call(path,'build',context=o['context'],**kw)['result']
for jobs in [1,4,8]:
    path,w,plan=fixture(c,f'jobs-{jobs}',8);o=seal(c,path,w);quarantine(c,w);v=build(path,o,jobs=jobs,delay_ms=20);assert v['executed']==9 and v['max_active']==jobs
    commits={e['node']:e['ns'] for e in v['events'] if e['event']=='committed'}
    for e in v['events']:
        if e['event']=='spawned':assert all(commits[d]<e['ns'] for d in e['deps'])
    case('source-free-causal-dag',jobs=jobs,oracle=o,catalog=verify_build(c,path,o,v))
path,w,plan=fixture(c,'dedup',8,duplicate=True);o=seal(c,path,w);v=build(path,o,jobs=8,delay_ms=15);assert v['executed']==2 and v['cache_hits']==7;case('shared-key-single-producer',catalog=verify_build(c,path,o,v))
path,w,plan=fixture(c,'edits');o=seal(c,path,w);verify_build(c,path,o,build(path,o));old=o
(w/'inputs/f0').write_bytes(b'changed\n');o=seal(c,path,w);v=build(path,o);assert v['executed']==2 and v['cache_hits']==3;verify_build(c,path,o,v)
assert c.call(path,'query',snapshot=old['snapshot'],name='inputs/f0')['result']['data']==bytes.fromhex(old['sources']['inputs/f0']).decode()
case('one-input-edit-local-ac',oracle=o)
(w/'unused').write_bytes(b'unobserved edit\n');o=seal(c,path,w);v=build(path,o);assert v['executed']==0 and v['cache_hits']==5;verify_build(c,path,o,v);case('unobserved-edit-full-action-reuse')
(w/'inputs/f0').rename(w/'inputs/renamed');plan['nodes'][0]['sources']=['inputs/renamed'];(w/'plan.json').write_bytes(canonical(plan));(w/'unused').unlink();plan['nodes']=plan['nodes'][:-1];(w/'plan.json').write_bytes(canonical(plan));o=seal(c,path,w);v=build(path,o);assert v['executed']==0;verify_build(c,path,o,v);case('rename-delete-preserves-byte-contract')
plan['nodes'][0]['flavor']='new flavor';(w/'plan.json').write_bytes(canonical(plan));o=seal(c,path,w);v=build(path,o);assert v['executed']==2;verify_build(c,path,o,v);case('flavor-invalidates-dependent-actions')
plan['nodes'][-1]['deps'].reverse();(w/'plan.json').write_bytes(canonical(plan));o=seal(c,path,w);v=build(path,o);assert v['executed']==1;verify_build(c,path,o,v);case('ordered-inputs-in-key')
for all_ in [False,True]:
    path,w,plan=fixture(c,'cancel-'+str(all_));o=seal(c,path,w);v=build(path,o,requests=64,cancel_after_spawn=1,cancel_all=all_,delay_ms=100)
    assert v['published']!=all_;assert v['remaining_requests']==(0 if all_ else 63)
    if all_:c.call(path,'exact',context=o['context'],expect=2);v=build(path,o)
    case('cancel-all' if all_ else 'cancel-one',catalog=verify_build(c,path,o,v))
for mode in ['failure','timeout']:
    path,w,plan=fixture(c,mode)
    if mode=='failure':plan['nodes'][0]['flavor']='__fail__';(w/'plan.json').write_bytes(canonical(plan))
    o=seal(c,path,w);v=c.call(path,'build',context=o['context'],expect=2,delay_ms=200 if mode=='timeout' else 0,timeout_ms=10 if mode=='timeout' else 5000);c.call(path,'exact',context=o['context'],expect=2);case(mode,error=v['value']['error'])
for fault in ['execution_after_output','execution_before_action_commit','execution_after_action_commit','execution_before_target_commit']:
    path,w,plan=fixture(c,fault);o=seal(c,path,w);c.call(path,'build',context=o['context'],jobs=1,fault=fault,expect=86);c.call(path,'inspect',op='composition');c.call(path,'exact',context=o['context'],expect=2);v=build(path,o,jobs=1)
    expected_count={'execution_after_output':5,'execution_before_action_commit':5,'execution_after_action_commit':4,'execution_before_target_commit':0}[fault];assert v['executed']==expected_count
    case(fault,catalog=verify_build(c,path,o,v))
path,w,plan=fixture(c,'supervisor-death');o=seal(c,path,w);probe=Probe(c,path,'build',context=o['context'],pause='after_spawn',delay_ms=4000);child=probe.first['child'];probe.finish(kill=True)
deadline=time.monotonic()+5
while psutil.pid_exists(child) and time.monotonic()<deadline:
    try:
        if psutil.Process(child).status()==psutil.STATUS_ZOMBIE:break
    except psutil.NoSuchProcess:break
    time.sleep(.02)
assert not psutil.pid_exists(child) or psutil.Process(child).status()==psutil.STATUS_ZOMBIE
c.runner.log(dict(kind='contained_child_verified',pid=child));v=build(path,o);case('supervisor-death-contained-child',catalog=verify_build(c,path,o,v))
path,w,plan=fixture(c,'capture-race');probe=Probe(c,path,'capture',workspace=str(w),pause='after_capture');(w/'inputs/f0').write_bytes(b'changed during capture');v=probe.finish(expect=2);assert 'changed between scans' in v['error'];case('intervening-source-edit-rejected')
for mode in ['unsafe-name','case-collision','symlink','oversize','too-many-children']:
    path,w,plan=fixture(c,'invalid-'+mode)
    if mode=='unsafe-name':(w/'bad name').write_bytes(b'x')
    elif mode=='case-collision':(w/'Case').write_bytes(b'a');(w/'case').write_bytes(b'b')
    elif mode=='symlink':
        try:(w/'link').symlink_to(w/'inputs/f0')
        except OSError as e:case('symlink-capability-unavailable',error=str(e));continue
    elif mode=='oversize':(w/'huge').write_bytes(b'x'*65537)
    else:
        for i in range(65):(w/f'x{i}').write_bytes(b'x')
    if mode=='case-collision' and len([p for p in w.iterdir() if p.name.lower()=='case'])==1:case('case-collision-not-representable-on-host');continue
    v=c.call(path,'capture',workspace=str(w),expect=2);case('reject-'+mode,error=v['value']['error'])
path,w,plan=fixture(c,'execute-bit');o=seal(c,path,w)
if os.name!='nt':
    os.chmod(w/'inputs/f0',0o755);o2=seal(c,path,w);assert o2['snapshot']!=o['snapshot'];case('execute-bit-sealed')
else:case('execute-bit-unavailable-explicit')
path,w,plan=fixture(c,'corrupt-ac');o=seal(c,path,w);v=build(path,o);root=v['roots']['root'];db=sqlite3.connect(path/'index.db');db.execute('DELETE FROM cas_bindings WHERE k=?',(binding(o['context'],'//:build'),));db.execute('DELETE FROM cas_records WHERE k=?',(bytes.fromhex(root),));db.commit();db.close();v=c.call(path,'build',context=o['context'],expect=2);case('corrupt-ac-closure-rejected',error=v['value']['error'])
path,w,plan=fixture(c,'quota-retry',q=32);o=seal(c,path,w)
# Fill the shared arena through the existing c3 synthetic demand path, then retry real actions.
source=c.out/'integer.txt';source.write_bytes(b'7\n');pure=c.call(path,'seal',op='composition',source=str(source),count=100000)['result'];source.unlink();c.call(path,'build',op='composition',context=pure['context'],expect=2);v=build(path,o);case('shared-arena-failure-then-actions',catalog=verify_build(c,path,o,v))
path,w,plan=fixture(c,'held-consumer');o=seal(c,path,w);v=build(path,o);reader=Probe(c,path,'hold',context=o['context'])
c.call(path,'unbind',op='composition',context=o['context'],label='//:build');assert c.call(path,'logical-gc',op='composition')['result']['deferred_pinned'];c.call(path,'relocate',op='composition');assert c.call(path,'gc',op='composition')['result']['pinned']
reader.p.stdin.write(b'read\n');reader.p.stdin.flush();held=reader.line();assert held['held_ids']==[v['target'],*v['roots'].values()];reader.finish();assert c.call(path,'logical-gc',op='composition')['result']['removed']>=1;c.call(path,'relocate',op='composition');c.call(path,'gc',op='composition');case('held-target-and-output-survive-relocation',catalog=verify_catalog(path))
path,w,plan=fixture(c,'runtime-mismatch');o=seal(c,path,w);mutant=c.out/('mutant.exe' if os.name=='nt' else 'mutant');shutil.copy2(c.binary,mutant)
with mutant.open('ab') as f:f.write(b'PBE-fixture-runtime-identity-change\n')
c.runner.log(dict(kind='fixture_runtime_mutation',path=str(mutant),sha256=sha(mutant),source_sha256=sha(c.binary)));original=c.runner.exe;c.runner.exe=str(mutant)
try:v=c.call(path,'build',context=o['context'],expect=2);assert 'runtime differs' in v['value']['error']
finally:c.runner.exe=original
verify_build(c,path,o,build(path,o));case('runtime-identity-fail-closed')
for invalid in ['cycle','unknown-dependency','unsafe-source','unknown-field']:
    path,w,plan=fixture(c,'plan-'+invalid)
    if invalid=='cycle':plan['nodes'][0]['deps']=['root']
    elif invalid=='unknown-dependency':plan['nodes'][0]['deps']=['absent']
    elif invalid=='unsafe-source':plan['nodes'][0]['sources']=['../escape']
    else:plan['secret-unknown']=True
    (w/'plan.json').write_bytes(canonical(plan));snapshot=c.call(path,'capture',workspace=str(w))['result']['snapshot'];v=c.call(path,'seal',snapshot=snapshot,expect=2);case('reject-plan-'+invalid,error=v['value']['error'])
path,w,plan=fixture(c,'missing-action-definition');o=seal(c,path,w);v=build(path,o);_,_,keys=expected(o);db=sqlite3.connect(path/'index.db');db.execute('DELETE FROM cas_bindings WHERE k=?',(binding(o['context'],'//:build'),));db.execute('DELETE FROM cas_records WHERE k=?',(bytes.fromhex(keys['n0']),));db.commit();db.close();v=c.call(path,'build',context=o['context'],expect=2);assert 'CAS record' in v['value']['error'];case('missing-action-definition-fail-closed',error=v['value']['error'])
save(c.out/'summary.json',dict(status='pass',cases=len(cases),calls=len(c.rows),max_sampled_tree_rss=max(r['sampled_tree_peak_rss'] or 0 for r in c.rows)))
