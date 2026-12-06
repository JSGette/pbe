"""Independent bytes, cross-process lifetime/GC tests and finite two-stage model."""
import argparse,hashlib,json,random,shutil,sqlite3
from pathlib import Path
from common import HERE,Runner,Holder,call,seed,sql,digest,save,line
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--version',default='rp1');p.add_argument('--name',default='readpath-proof-v1');p.add_argument('--modes',nargs='+',default=['durable','epoch']);a=p.parse_args()
base=Path(a.root);out=base/a.name;out.mkdir(exist_ok=False)
build=json.loads((base/f'build-{a.version}/build.json').read_text(encoding='utf-8'));binary=build['binary'];assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest()==binary['sha256']
for path in [Path(__file__),HERE/'common.py',HERE/'EPOCH-PROTOCOL.md',HERE/'SHORT-EPOCH-PROTOCOL.md']:shutil.copy2(path,out/path.name)
r=Runner(binary['path'],out/'native');cases=[];live=[]
def passed(name,**kw):cases.append(dict(case=name,pass_=True,**kw));print(name,flush=True)
def gc(path):return call(r,path,'gc')['value']['result']
def read(path,mode='epoch',indices=(),**kw):
    v=call(r,path,mode=mode,indices=list(indices),**kw)['value']['result']['samples'][0]
    assert v['consumed']['digest']==digest(indices) and v['record_reads']==1+len(indices)
    access=v['lookup']['sql_access'];assert access['denied']==0
    assert set(access['reads'])<=set(['records','bindings','leases'])
    assert not access['writes'] if mode!='durable' else set(access['writes'])<=set(['leases'])
    return v
try:
    path=out/'large.db';root,ids=seed(r,path,64)
    for mode in a.modes:
        for indices in [[],[0],[0,31,63],list(range(64))]:
            assert read(path,mode,indices)['root']==root;passed('independent-selective-bytes',mode=mode,indices=indices)
    raw_bytes=sql(r,path,'SELECT data FROM records WHERE id=?',(root,))[0][0]
    sql(r,path,'INSERT INTO bindings VALUES (?,?,?,1)',('p04-chunks-v1','//:alias',root))
    for mode in a.modes:
        value=call(r,path,mode=mode,raw=True,label='//:alias')['value']['result']['samples'][0]
        assert value['root']==root and value['consumed']['digest']==hashlib.sha256(raw_bytes).hexdigest()
        assert value['record_reads']==1;passed('raw-root-and-explicit-logical-label',mode=mode)
    for mode in a.modes:
        call(r,path,expect=2,mode=mode,label='//:missing',raw=True)
        call(r,path,expect=2,mode=mode,raw=True,indices=[0]);assert not gc(path)['deferred'];passed('raw-root-negative-cleanup',mode=mode)
        for kw in [dict(context='wrong'),dict(indices=[64]),dict(indices=[-1])]:
            call(r,path,expect=2,mode=mode,**kw);assert not gc(path)['deferred'];passed('negative-releases-guard',mode=mode,config=kw)
    for target,indices in [(root,[]),(ids[31],[31])]:
        old=sql(r,path,'SELECT kind,data,refs FROM records WHERE id=?',(target,))[0]
        for fault in ['kind','data','missing']:
            if fault=='kind':sql(r,path,'UPDATE records SET kind=? WHERE id=?',('wrong',target))
            elif fault=='data':sql(r,path,'UPDATE records SET data=? WHERE id=?',(b'broken',target))
            else:sql(r,path,'DELETE FROM records WHERE id=?',(target,))
            for mode in a.modes:call(r,path,expect=2,mode=mode,indices=indices)
            sql(r,path,'INSERT OR REPLACE INTO records VALUES (?,?,?,?)',(target,*old))
            assert not gc(path)['deferred'];assert read(path,indices=indices)['root']==root
            passed('corruption-or-missing-fails-closed',target='root' if target==root else 'chunk',fault=fault)
    gate=path.with_suffix('.gc-epoch');original=gate.read_bytes()
    gate.write_bytes(b'X'*len(original));r.log({'kind':'fault','case':'corrupt-gate'})
    for mode in a.modes:
        if mode!='durable':call(r,path,expect=2,mode=mode)
    call(r,path,'gc',expect=2);gate.write_bytes(original)
    moved=gate.with_suffix('.fault-backup');gate.rename(moved);r.log({'kind':'fault','case':'missing-gate'})
    for mode in a.modes:
        if mode!='durable':call(r,path,expect=2,mode=mode)
    call(r,path,'gc',expect=2);moved.rename(gate);passed('invalid-or-missing-gate-fails-closed')
    r.call(dict(op='p04',action='seed',path=str(path),count=64));assert read(path)['root']==root
    r.call(dict(op='p04',action='seed',path=str(path),count=63),expect=2);assert read(path)['root']==root;passed('duplicate-and-conflicting-publication')
    for mode in [m for m in a.modes if m!='durable']:
        sql(r,path,'UPDATE bindings SET admitted=1')
        holder=Holder(r,binary['path'],path,mode);live.append(holder)
        r.call(dict(op='p04',action='revoke',path=str(path)));call(r,path,expect=2,mode=mode)
        assert holder.send('read')['digest']==digest([0]);assert gc(path)['deferred'];holder.close();live.remove(holder)
        assert not gc(path)['deferred'];assert sql(r,path,'SELECT count(*) FROM records')[0][0]==65;passed('revocation-keeps-held-and-retained-data',mode=mode)
    for mode in a.modes:
        for death in [False,True]:
            path=out/f'{mode}-{death}.db';seed(r,path)
            hs=[Holder(r,binary['path'],path,mode) for _ in range(2)];live+=hs
            call(r,path,'unbind');assert gc(path)['deferred']==(mode!='durable')
            for i,h in enumerate(hs):
                assert h.send('read')['digest']==digest([0]);h.close(kill=death);live.remove(h)
                v=gc(path);assert v['deferred']==(mode!='durable' and i==0)
                if i==0:assert hs[1].send('read')['digest']==digest([0])
            assert sql(r,path,'SELECT count(*) FROM records')[0][0]==0
            assert not gc(path)['deferred'];passed('two-independent-holders',mode=mode,death=death)
    # Actual overlapping process launch: holder admission races unbind and GC.
    import subprocess
    race_modes=[m for m in a.modes if m!='durable']
    for race in range(32*len(race_modes)):
        mode=race_modes[race//32]
        path=out/f'race-{race}.db';seed(r,path,1)
        argv=[binary['path'],json.dumps(dict(op='readpath',action='hold',path=str(path),mode=mode,indices=[0]))]
        r.log({'kind':'race_holder_start','argv':argv});proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        call(r,path,'unbind');v=gc(path);event=json.loads(line(r,proc));r.log({'kind':'race_holder_first','pid':proc.pid,'value':event})
        if event.get('ready'):
            assert v['deferred'];proc.stdin.write(b'read\n');proc.stdin.flush();readout=json.loads(line(r,proc));assert readout['digest']==digest([0]);r.log({'kind':'race_read','pid':proc.pid,'value':readout})
            if race%2:proc.kill()
            else:proc.stdin.write(b'release\n');proc.stdin.flush();released=json.loads(line(r,proc));assert released['status']=='pass';r.log({'kind':'race_release','pid':proc.pid,'value':released})
        else:assert event['status']=='error'
        proc.wait(timeout=10);r.log({'kind':'race_holder_finish','pid':proc.pid,'exit_code':proc.returncode,'stderr':proc.stderr.read().decode(errors='replace')})
        assert not gc(path)['deferred'];assert sql(r,path,'SELECT count(*) FROM records')[0][0]==0
        passed('admission-unbind-gc-race',race=race,mode=mode,admitted=bool(event.get('ready')))
finally:
    for h in live:
        if h.p.poll() is None:h.close(kill=True)

checks=0;events={}
for seed_id in range(10000):
    rng=random.Random(seed_id);owned=True;admitted=True;present=True;readers={};exclusive=False
    for step in range(100):
        event=rng.randrange(9);who=rng.randrange(4);events[event]=events.get(event,0)+1
        if event==0 and who not in readers and not exclusive:readers[who]='gate'
        elif event==1 and readers.get(who)=='gate':
            if admitted and present:readers[who]='active'
            else:del readers[who]
        elif event in (2,3):readers.pop(who,None) # close / process death
        elif event==4:owned=False;admitted=False
        elif event==5:admitted=False # revocation leaves ownership intact
        elif event==6 and not readers and not exclusive:exclusive=True
        elif event==7 and exclusive:
            if not owned:present=False
            exclusive=False
        elif event==8 and not exclusive:present=True;owned=True;admitted=True
        assert not exclusive or not readers
        assert not any(state=='active' for state in readers.values()) or present
        checks+=2
passed('finite-two-stage-epoch-model',seeds=10000,events=1000000,assertions=checks)
save(out/'result.json',dict(status='pass',host=a.host,binary=binary,modes=a.modes,cases=cases,count=len(cases),model_assertions=checks,model_event_counts=events,scope='finite model plus explicit real processes; no exhaustive distributed/power-cut proof'))
print(json.dumps({'status':'pass','host':a.host,'cases':len(cases),'model_assertions':checks}))
