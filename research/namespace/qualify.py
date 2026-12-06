import argparse,json,random,subprocess,sqlite3
from pathlib import Path
from nscommon import Campaign,save,capture
from nsmodel import canonical,entry,audit
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);cases=[]
def note(name,**kw):cases.append(dict(case=name,status='pass',**kw));save(c.out/'qualification.json',cases);print(json.dumps(cases[-1]),flush=True)
def init(name,q=128<<20):path=c.out/name;c.ns(path,'init',quota=q);return path
def verify(path,v,es):
    want=canonical(es);assert v['snapshot']==want['snapshot'] and v['root']==want['root'],(v,want)
    ordered=sorted(es,key=lambda e:e['path'].lower());return audit(path,v['snapshot'],lambda i:ordered[i])
widequota=init('namespace-quota-4g',4<<30);wq=c.ns(widequota,'seed',count=10000);assert audit(widequota,wq['snapshot'],lambda i:entry(f'f{i:08}'))['entries']==10000;note('namespace-4g-admission')
store=init('canonical');raw=[dict(path=f'f{i:04}',data=str(i%4)) for i in range(300)];es={e['path']:entry(**e) for e in raw}
v=c.ns(store,'seed',entries=raw,head='main');verify(store,v,list(es.values()));initial=v.copy();generation=1
rng=random.Random(632019)
for batch in range(16):
    edits=[]
    for j in range(13):
        key=f'f{rng.randrange(420):04}'
        if key in es and rng.randrange(3)==0:edits.append(dict(path=key,delete=True));del es[key]
        else:data=f'v{batch}-{j}';edits.append(dict(path=key,data=data));es[key]=entry(key,data)
    v=c.ns(store,'edit',snapshot=v['snapshot'],head='main',generation=generation,edits=edits);generation+=1;verify(store,v,list(es.values()))
note('random-edit-order-canonical',batches=16,mutations=208)
restore=[dict(path=e,delete=True) for e in es if e not in {r['path'] for r in raw}]+raw
v=c.ns(store,'edit',snapshot=v['snapshot'],head='main',generation=generation,edits=restore);generation+=1;assert v['snapshot']==initial['snapshot'];note('revert-identical-root')
c.ns(store,'edit',expect=2,snapshot=v['snapshot'],head='main',generation=1,edits=[dict(path='f0000',data='ABA')]);assert c.ns(store,'head',head='main')['generation']==generation;note('ABA-generation-rejected')
for label,edits in [('case-alias',[dict(path='F0000')]),('missing-delete',[dict(path='absent',delete=True)]),('invalid-path',[dict(path='../x')]),('invalid-type',[dict(path='x',kind='socket')]),('directory-data',[dict(path='x',kind='directory',data='x')]),('directory-executable',[dict(path='x',kind='directory',executable=True)])]:
    c.ns(store,'edit',expect=2,snapshot=v['snapshot'],head='main',generation=generation,edits=edits);assert c.ns(store,'head',head='main')['snapshot']==initial['snapshot'];note(label)
assert c.ns(store,'lookup',snapshot=v['snapshot'],key='F0000')['value']['entry'] is None;note('exact-case-lookup')
for count in [0,1,64,65,128,129]:
    raw=[dict(path=f'x{i:04}',data=str(i)) for i in range(count)];s=c.ns(store,'seed',entries=raw);verify(store,s,[entry(**e) for e in raw]);note('leaf-boundary',count=count)
raw=[dict(path=f'x{i:04}',data=str(i)) for i in range(130)];s=c.ns(store,'seed',entries=raw)
for remaining in [128,64,1,0]:
    edits=[dict(path=e['path'],delete=True) for e in raw[remaining:]];raw=raw[:remaining];s=c.ns(store,'edit',snapshot=s['snapshot'],edits=edits);verify(store,s,[entry(**e) for e in raw]);note('delete-collapse',remaining=remaining)
typed=[dict(path='dir',kind='directory'),dict(path='dir/file',data='script',executable=True),dict(path='link',kind='symlink',data='dir/file')]
s=c.ns(store,'seed',entries=typed);verify(store,s,[entry('dir',kind=1),entry('dir/file','script',executable=True),entry('link','dir/file',kind=2)]);note('semantic-kinds-and-mode')
for depth in [1,16,128,1024]:
    s=c.ns(store,'seed',depth=depth);es=[entry('/'.join(['d']*i),kind=0 if i==depth else 1) for i in range(1,depth+1)];verify(store,s,es)
    key='/'.join(['d']*depth);t=c.ns(store,'edit',snapshot=s['snapshot'],edits=[dict(path=key,data='deep')]);es[-1]=entry(key,'deep');verify(store,t,es);note('logical-depth',depth=depth,stats=t['stats'])
for window in [32,128,1024]:
    s=c.ns(store,'seed',count=2000);start=2000-window;x=c.ns(store,'range',snapshot=s['snapshot'],start=f'f{start:08}',limit=window);y=c.ns(store,'range',snapshot=s['snapshot'],offset=start,limit=window)
    assert x['value']['entries']==y['value']['entries'] and x['value']['digest']==y['value']['digest'];note('seek-ordinal-equality',window=window,seek=x['stats'],ordinal=y['stats'])
for fault,newhead in [('namespace_before_head',False),('after_pack_write',False),('after_pack_sync',False),('before_index_commit',False),('after_index_commit',True),('namespace_after_head',True)]:
    path=init('fault-'+fault);s=c.ns(path,'seed',count=32,head='main');c.ns(path,'edit',expect=86,fault=fault,snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path='f00000000',data='new')]);c.ns(path,'inspect');h=c.ns(path,'head',head='main');assert (h['snapshot']!=s['snapshot'])==newhead;assert h['generation']==(2 if newhead else 1);audit(path,h['snapshot']);note('crash-publication',fault=fault,new_head=newhead)
path=init('fault-batch');s=c.ns(path,'seed',count=1,head='main');c.ns(path,'seed',expect=86,fault='namespace_after_batch',count=100000,head='main',generation=1);assert c.ns(path,'head',head='main')['snapshot']==s['snapshot'];gc=c.ns(path,'logical-gc');note('intermediate-batch-unpublished',gc=gc)
path=init('quota',32<<20);s=c.ns(path,'seed',count=10,head='main');c.ns(path,'seed',expect=2,count=1000000,head='main',generation=1);assert c.ns(path,'head',head='main')['snapshot']==s['snapshot'];c.ns(path,'logical-gc');c.ns(path,'relocate');c.ns(path,'gc');t=c.ns(path,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path='f00000000',data='retry')]);audit(path,t['snapshot']);note('quota-rejection-retry')
for count in [8,16]:
    path=init('readers-'+str(count));s=c.ns(path,'seed',count=10000,head='main');probes=[]
    try:
        for i in range(count):
            config=dict(op='namespace',action='hold',path=str(path),snapshot=s['snapshot']);argv=[str(c.binary),json.dumps(config)];c.runner.log(dict(kind='reader_start',argv=argv));proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);first=json.loads(capture.OriginalRunner.line(c.runner,proc,30));assert first['ready'];probes.append(proc)
        t=c.ns(path,'edit',snapshot=s['snapshot'],head='main',generation=1,edits=[dict(path='f00000000',data='changed')]);c.ns(path,'unbind',snapshot=s['snapshot']);assert c.ns(path,'logical-gc')['deferred_pinned'];rel=c.ns(path,'relocate');gc=c.ns(path,'gc')
        for proc in probes:
            proc.stdin.write(b'read\n');proc.stdin.flush();read=json.loads(capture.OriginalRunner.line(c.runner,proc,30));assert read['root']==s['root'];c.runner.log(dict(kind='reader_old_location',pid=proc.pid,value=read))
    finally:
        for proc in probes:
            proc.stdin.write(b'release\n');proc.stdin.flush();out,err=proc.communicate(timeout=30);assert proc.returncode==0,(out,err);c.runner.log(dict(kind='reader_finish',pid=proc.pid,exit_code=proc.returncode,stdout=out.decode(),stderr=err.decode()))
    removed=c.ns(path,'logical-gc');c.ns(path,'relocate');c.ns(path,'gc');audit(path,t['snapshot']);c.ns(path,'lookup',expect=2,snapshot=s['snapshot'],key='f00000000');note('old-readers-publication-reclamation',readers=count,removed=removed,held_gc=gc,held_relocation=rel)
for corruption in ['missing','payload']:
    path=init('corrupt-'+corruption);s=c.ns(path,'seed',count=1000);db=sqlite3.connect(path/'index.db');key=bytes.fromhex(s['root']);loc=db.execute('SELECT v FROM cas_records WHERE k=?',(key,)).fetchone()[0]
    if corruption=='missing':db.execute('DELETE FROM cas_records WHERE k=?',(key,));db.commit()
    else:
        gen=int.from_bytes(loc[:4],'little');off=int.from_bytes(loc[4:12],'little')
        with (path/f'pack-{gen:08}.dat').open('r+b') as f:f.seek(off+20);b=f.read(1);f.seek(off+20);f.write(bytes([b[0]^1]))
    db.close();c.runner.log(dict(kind='intentional_corruption',path=str(path),type=corruption,key=s['root']));c.ns(path,'lookup',expect=2,snapshot=s['snapshot'],key='f00000000');note('corruption-rejected',type=corruption)
# Point adapter into the existing action graph, including local AC reuse.
path=c.out/'actions';c.call(path,'init',quota=128<<20);plan=dict(nodes=[dict(id='leaf',sources=['input'],deps=[],flavor='leaf'),dict(id='root',sources=[],deps=['leaf'],flavor='root')],roots=['root'])
s=c.ns(path,'seed',entries=[dict(path='plan.json',data=json.dumps(plan,sort_keys=True,separators=(',',':'))),dict(path='input',data='7\n')]);ctx=c.call(path,'seal',snapshot=s['snapshot'])['result']['context'];built=c.call(path,'build',context=ctx)['result'];exact=c.call(path,'exact',context=ctx)['result'];assert exact['roots']==built['roots'] and not exact['scheduler_entered']
t=c.ns(path,'edit',snapshot=s['snapshot'],edits=[dict(path='input',data='9\n')]);ctx2=c.call(path,'seal',snapshot=t['snapshot'])['result']['context'];built2=c.call(path,'build',context=ctx2)['result'];assert built2['roots']!=built['roots'];assert c.call(path,'exact',context=ctx)['result']['roots']==built['roots'];note('point-action-adapter-old-and-new-AC')
save(c.out/'complete.json',dict(status='pass',cases=len(cases),calls=len(c.rows)));print(json.dumps(dict(status='pass',cases=len(cases),calls=len(c.rows))))
