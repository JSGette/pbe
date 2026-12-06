import argparse
from model import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);cases=[];oracles=[]
def case(name,**data):
    cases.append(dict(name=name,status='pass',**data));save(c.out/'cases.json',cases);print(name,flush=True)

ids=[]
for batch in [1,16,64,256]:
    store,w,m,v=ingress(c,f'batch-{batch}',64,batch=batch)
    assert v['batch']['peak_records']<=batch and v['batch']['peak_encoded_bytes']<=256<<10
    ids.append(v['snapshot']);read_model(c,store,v['snapshot'],m)
    case(f'batch-{batch}',snapshot=v['snapshot'],batch=v['batch'])
assert len(set(ids))==1
store,w,m,v=ingress(c,'byte-budget',16,size=65536,batch=256)
assert v['batch']['peak_encoded_bytes']<=256<<10 and v['batch']['peak_records']<=4
case('byte-budget',batch=v['batch'])
for limit in [0,257]:
    c.call(store,'capture',workspace=str(w),batch_records=limit,expect=2)
case('invalid-batch-bound')

base=c.out/'quota-reject';base.mkdir();w=base/'workspace';w.mkdir();store=base/'cas';c.call(store,'init',quota=32*MiB)
for i in range(256):
    folder=w/f'd{i//32}';folder.mkdir(exist_ok=True);(folder/f'f{i}').write_bytes(i.to_bytes(4,'little')*16384)
m=model_from_workspace(w);snapshot=model_snapshot(m)
v=c.call(store,'capture',workspace=str(w),snapshot_format='v2',batch_records=64,expect=2);assert 'Backpressure' in v['value']['error']
with sqlite3.connect(store/'index.db') as db:assert db.execute('SELECT v FROM cas_bindings WHERE k=?',(binding(snapshot,'//:snapshot'),)).fetchone() is None
for path in w.rglob('*'):
    if path.is_file():path.write_bytes(b'small')
m=model_from_workspace(w);v=c.call(store,'capture',workspace=str(w),snapshot_format='v2')['result'];assert v['snapshot']==model_snapshot(m);verify_catalog(store)
case('quota-rejection-no-snapshot-smaller-retry')

store,w,m,v=ingress(c,'edits',8);original=copy.deepcopy(m);old=v['snapshot'];head=new_head(c,store,old);quarantine(c,w)
history=[(old,original)]
sequences=[
 [write_op('d0/f0',b'changed')],
 [dict(op='mkdir',path='new'),write_op('new/x',b'added')],
 [dict(op='mode',path='new/x',executable=True)],
 [dict(op='rename',path='new/x',to='new/y')],
 [dict(op='remove',path='new/y'),dict(op='remove',path='new')],
 [write_op('d0/f0',bytes.fromhex(original['d0/f0']['data_hex']))],
]
for i,ops in enumerate(sequences):
    head,m=edit_model(c,store,head,m,ops);history.append((head['snapshot'],copy.deepcopy(m)));oracles.append(dict(ops=ops,model=m,snapshot=head['snapshot']))
assert head['snapshot']==old
case('edit-operations-and-revert',generations=head['generation'])
for snap,model in history:read_model(c,store,snap,model)
case('old-snapshots-without-workspace')
stable=dict(head);head,m=edit_model(c,store,head,m,[write_op('d0/f0',bytes.fromhex(original['d0/f0']['data_hex']))]);assert head['snapshot']==stable['snapshot']
case('noop-identity-generation-advances')
for label,base,gen in [('stale-generation',old,1),('wrong-base','00'*32,head['generation'])]:
    c.call(store,'source-edit',head='main',base=base,generation=gen,edits=[write_op('d0/f0',b'bad')],expect=2)
    assert c.call(store,'source-head',head='main')['result']['snapshot']==head['snapshot']
    case(label)
head,m=edit_model(c,store,head,m,[write_op('d0/f7',b'z'*65536)]);assert c.rows[-1]['value']['result']['result']['stats']['changed_bytes']==65536
case('64KiB-file-control-transport')
invalid=[
 [write_op('../escape',b'x')],
 [write_op('d0/F0',b'x')],
 [write_op('d0/f0/child',b'x')],
 [dict(op='remove',path='absent')],
 [dict(op='mode',path='d0',executable=True)],
 [dict(op='rename',path='d0/f0',to='d0/f1')],
 [write_op('d0/f0',b'ok'),dict(op='remove',path='absent')],
 [write_op('d0/f0',b'x'*40000),write_op('d0/f1',b'y'*40000)],
 [write_op('d0/f0',b'x')]*17,
 [{**write_op('d0/f0',b'x'),'unknown':True}],
]
for i,ops in enumerate(invalid):
    c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=ops,expect=2)
    assert c.call(store,'source-head',head='main')['result']==dict(snapshot=head['snapshot'],generation=head['generation'])
    case(f'atomic-invalid-{i}')
for fault,committed in [('source_before_head_commit',False),('source_after_head_commit',True)]:
    base=dict(head);before_model=copy.deepcopy(m);ops=[write_op('d0/f1',fault.encode())];want=apply_model(m,ops)
    c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=ops,fault=fault,expect=86)
    got=c.call(store,'source-head',head='main')['result']
    assert got==dict(snapshot=model_snapshot(want) if committed else head['snapshot'],generation=head['generation']+int(committed))
    if committed:head=got;m=want
    else:head,m=edit_model(c,store,head,m,ops)
    read_model(c,store,base['snapshot'],before_model)
    case(fault)
# A paused publisher owns the writer lock; an independent process must not commit.
ops=[write_op('d0/f2',b'concurrent')];probe=Probe(c,store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=ops,pause='before_head_commit')
c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=[write_op('d0/f3',b'loser')],expect=2)
c.call(store,'query',snapshot=old,name='d0/f0')
result=probe.finish();assert result['status']=='pass';head=c.call(store,'source-head',head='main')['result'];m=apply_model(m,ops);assert head['snapshot']==model_snapshot(m)
case('competing-publisher-and-old-reader')
c.call(store,'source-edit',head='main',base=stable['snapshot'],generation=stable['generation'],edits=ops,expect=2)
case('ABA-stale-editor-rejected')
c.call(store,'gc',op='composition');read_model(c,store,old,original);read_model(c,store,head['snapshot'],m);case('old-root-GC-retention')

# Interrupted ingress may leave unbound candidates, never a partial new snapshot.
for fault in ['source_after_batch','source_before_snapshot','source_after_snapshot']:
    base=c.out/fault;base.mkdir();w=base/'workspace';w.mkdir();(w/'a').write_bytes(b'unique');store=base/'cas';c.call(store,'init',quota=32*MiB)
    m=model_from_workspace(w);snapshot=model_snapshot(m)
    c.call(store,'capture',workspace=str(w),snapshot_format='v2',batch_records=1,fault=fault,expect=86)
    with sqlite3.connect(store/'index.db') as db:bound_now=db.execute('SELECT v FROM cas_bindings WHERE k=?',(binding(snapshot,'//:snapshot'),)).fetchone()
    assert bool(bound_now)==(fault=='source_after_snapshot')
    v=c.call(store,'capture',workspace=str(w),snapshot_format='v2',batch_records=64)['result'];assert v['snapshot']==snapshot;verify_catalog(store);case(fault)

# Two equal scans can synthesize a source tree that never existed atomically.
base=c.out/'mixed-live-negative';base.mkdir();w=base/'workspace';w.mkdir();(w/'a').write_bytes(b'0');(w/'b').write_bytes(b'1');store=base/'cas';c.call(store,'init',quota=32*MiB)
probe=Probe(c,store,'capture',workspace=str(w),snapshot_format='v2',trace_scan=True)
states=[];events=[]
for pass_ in [1,2]:
    assert probe.first['pass']==pass_ and probe.first['name']=='a';events.append(probe.first)
    (w/'b').write_bytes(b'1');states.append([ (w/'a').read_text(),(w/'b').read_text() ])
    (w/'a').write_bytes(b'0');states.append(['0','1'])
    probe.p.stdin.write(b'continue\n');probe.p.stdin.flush();point=probe.line();assert point['name']=='b' and point['pass']==pass_;events.append(point)
    (w/'a').write_bytes(b'1');states.append(['1','1']);(w/'b').write_bytes(b'0');states.append(['1','0'])
    probe.p.stdin.write(b'continue\n');probe.p.stdin.flush();probe.first=probe.line()
v=probe.first;probe.p.wait(timeout=10);assert probe.p.returncode==0 and v['status']=='pass'
c.runner.log(dict(kind='probe_finish',pid=probe.p.pid,exit_code=probe.p.returncode,stderr=probe.p.stderr.read().decode()))
assert ['0','0'] not in states
mixed={'a':dict(kind='file',data_hex=b'0'.hex(),executable=False),'b':dict(kind='file',data_hex=b'0'.hex(),executable=False)}
assert v['result']['result']['snapshot']==model_snapshot(mixed)
save(c.out/'mixed-live-negative.json',dict(status='limitation-confirmed',states=states,events=events,accepted=v,impossible_atomic_model=mixed))
case('two-scan-nonatomic-negative-control',interpretation='limitation confirmed, not atomicity pass')

# Edited immutable source drives actual actions with the default AC.
store,w,plan=fixture(c,'actions',4);m=model_from_workspace(w);v=c.call(store,'capture',workspace=str(w),snapshot_format='v2')['result'];head=new_head(c,store,v['snapshot']);quarantine(c,w)
def action_build(m,head):
    ctx=c.call(store,'seal',snapshot=head['snapshot'])['result']['context']
    runtime=ident('runtime',canonical(dict(protocol='builtin/pbe-action-tool/v1',sha256=sha(c.binary))))
    o=dict(snapshot=head['snapshot'],context=ctx,runtime=runtime.hex(),plan=plan,sources={k:v['data_hex'] for k,v in m.items() if v['kind']=='file'})
    v=c.call(store,'build',context=ctx,jobs=4)['result'];verify_build(c,store,o,v);return v
assert action_build(m,head)['executed']==5
head,m=edit_model(c,store,head,m,[write_op('inputs/f0',b'CAS edit')]);v=action_build(m,head);assert v['executed']==2 and v['cache_hits']==3
case('immutable-edit-actions-AC')
save(c.out/'oracles.json',oracles)
save(c.out/'summary.json',dict(status='pass',cases=len(cases),calls=len(c.rows),negative_control='two-scans-not-atomic',host=a.host))
