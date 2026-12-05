"""Distinct-root lifetime, admission, atomic publication and reclamation tests."""
import argparse,hashlib,json,os,shutil,sqlite3,subprocess,sys,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'));from measure import Runner
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):Path(p).write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n')
def identity(kind,data,refs):
    k=kind.encode();return hashlib.sha256(b'PBE/native-slice/record/v1\0'+len(k).to_bytes(8,'little')+k+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little')+''.join(refs).encode()).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--build',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);a=p.parse_args()
scratch=Path(a.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False);out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
bp=Path(a.build).resolve();build=load(bp);assert build['status']=='pass' and sha(build['binary']['path'])==build['binary']['sha256']
shutil.copytree(bp.parent,out/'build');r=Runner(build['binary']['path'],out/'native');active=[];checks=0
data={'status':'running','host':a.host,'build_sha256':sha(bp),'binary':build['binary'],'sources':{},'cases':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md',ROOT/'research/slice/measure.py']:
    h=sha(path);dest=out/'sources'/h/path.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);data['sources'][path.relative_to(ROOT).as_posix()]=h
def require(v):
    global checks
    assert v;checks+=1
def call(db,command,*args,**kwargs):return r.call([command,'--db',db,*args],**kwargs)
def value(db,command,*args):return call(db,command,*args)['value']['value']
def counts(db):return value(db,'counts')
def gc(db):return value(db,'gc')
def fresh(name,n=3):
    db=scratch/name/'graph.db';seed=value(db,'seed','--count',n);expected=[]
    for i in range(n):
        child=identity('blob',f'group-child-{i}'.encode(),[])
        raw=json.dumps({'context':'group-context','label':f'//:g{i:04}','child':child,'version':0},sort_keys=True,separators=(',',':')).encode();expected.append(identity('target',raw,[child]))
    require(seed['roots']==expected and len(set(expected))==n);return db,seed
def receive(s):
    proc,ident=s;raw=r.line(proc);require(bool(raw));v=json.loads(raw);r.log({'kind':'session_stdout','id':ident,'raw':raw.decode(),'value':v});return v
def start(db,n=3):
    argv=[r.exe,'serve','--db',str(db),'--count',str(n)];ident=uuid.uuid4().hex;r.log({'kind':'session_start','id':ident,'argv':argv})
    proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);s=(proc,ident);active.append(s);v=receive(s)
    require(v['event']=='held' and v['pin']['members']==n);require(v['pin']['group_id']==identity('pin-group',b'group-v1',v['roots']));return s,v
def send(s,instruction):
    proc,ident=s;r.log({'kind':'session_stdin','id':ident,'text':instruction});proc.stdin.write((instruction+'\n').encode());proc.stdin.flush()
def exchange(s,instruction):send(s,instruction);return receive(s)
def finish(s,kill=False):
    proc,ident=s
    if kill:proc.kill()
    proc.stdin.close();code=proc.wait(timeout=30);stdout=proc.stdout.read().decode();stderr=proc.stderr.read().decode(errors='replace')
    r.log({'kind':'session_finish','id':ident,'killed':kill,'exit_code':code,'stdout':stdout,'stderr':stderr});active.remove(s);require(code!=0 if kill else code==0)
def read_ok(s,i,root):
    v=exchange(s,f'read {i}');require(v['event']=='read' and v['root']==root and v['index']==i);require(v['lookup']['sql_access']=={'reads':{'bindings':4,'records':4},'writes':{},'denied':0})
def reject(s,instruction,message):
    v=exchange(s,instruction);require(v['event']=='rejected' and message in v['error']);finish(s)
def clean(db):
    value(db,'clear-bindings');gc(db);require(all(x==0 for x in counts(db).values()));require(not list(db.with_suffix('.leases').iterdir()))
    con=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True);require(con.execute('PRAGMA integrity_check').fetchall()==[('ok',)]);require(con.execute('PRAGMA foreign_key_check').fetchone() is None);con.close()
def done(name,db,detail=None):
    clean(db);data['cases'].append({'name':name,'status':'pass','checks_so_far':checks,'detail':detail});write(out/'result.json',data);print(name,'pass',flush=True)
try:
    for instruction in ('close','drop'):
        name='ordinary_'+instruction;db,seed=fresh(name);s,v=start(db);require(v['roots']==seed['roots'])
        for i,root in enumerate(seed['roots']):read_ok(s,i,root)
        v=exchange(s,instruction);require(v['event']==('closed' if instruction=='close' else 'dropped'))
        if instruction=='close':require(v['close']['reclaimed'])
        finish(s);require(counts(db)=={'records':6,'edges':3,'bindings':3,'leases':0});done(name,db)
    for name,args,message in [('empty_group',['--count',0],'1..1024'),('oversized_group',['--count',1025],'1..1024'),('duplicate_labels',['--keys-test','duplicate'],'duplicate'),('key_budget',['--keys-test','oversize'],'byte budget'),('context_budget',['--context','x'*4097],'byte budget')]:
        db,_=fresh(name);row=call(db,'serve',*args,expect=1);require(message in row['stderr']);require(counts(db)['records']==6 and counts(db)['leases']==0);require(not list(db.with_suffix('.leases').iterdir()));done(name,db)
    db,_=fresh('invalid_index');s,_=start(db);reject(s,'read 3','out of bounds');done('invalid_index',db)
    db,seed=fresh('read_budget');s,_=start(db,1)
    for _ in range(1024):read_ok(s,0,seed['roots'][0])
    reject(s,'read 0','budget exhausted');done('read_budget',db)
    db,seed=fresh('maximum_group',1024);v=value(db,'bench','--mode','group','--count',1024);require(v['roots']==seed['roots'] and v['record_reads']==1024 and v['close']['reclaimed']);done('maximum_group',db)
    db,_=fresh('missing_member');row=call(db,'serve','--count',4,expect=1);require('exact miss' in row['stderr']);require(counts(db)['records']==6 and counts(db)['leases']==0);done('missing_member',db)
    db,_=fresh('revoked_member');value(db,'revoke','--index',1);row=call(db,'serve',expect=1);require('exact miss' in row['stderr']);require(counts(db)['records']==6 and counts(db)['leases']==0);done('revoked_member',db)
    db,seed=fresh('active_revocation');s,_=start(db);value(db,'revoke','--index',1);read_ok(s,0,seed['roots'][0]);reject(s,'read 1','exact miss');done('active_revocation',db)
    db,seed=fresh('active_rebind');s,_=start(db);changed=value(db,'rebind','--index',1);reject(s,'read 1','root changed');v=value(db,'bench','--mode','group','--count',3);require(v['roots'][1]==changed['root']);done('active_rebind',db)
    db,seed=fresh('corrupt_member');s,_=start(db);value(db,'corrupt','--root',seed['roots'][1]);read_ok(s,0,seed['roots'][0]);reject(s,'read 1','integrity/type');done('corrupt_member',db)
    db,seed=fresh('admitted_unbind_gc');s,_=start(db);require(exchange(s,'paused 1')['event']=='admitted');value(db,'unbind-all');g=gc(db);pinned=counts(db)
    require(g['reaped_leases']==0 and pinned=={'records':7,'edges':6,'bindings':0,'leases':1})
    v=exchange(s,'continue');require(v['event']=='read' and v['root']==seed['roots'][1]);reject(s,'read 2','exact miss');released=counts(db);require(released=={'records':6,'edges':3,'bindings':0,'leases':0});done('admitted_unbind_gc',db,{'while_pinned':pinned,'after_close_before_full_gc':released})
    db,_=fresh('cancel_admitted');s,_=start(db);require(exchange(s,'paused 0')['event']=='admitted');v=exchange(s,'cancel');require(v['event']=='rejected' and 'cancelled' in v['error']);finish(s);require(counts(db)['records']==6);done('cancel_admitted',db)
    db,seed=fresh('shared_close');s1,v1=start(db);s2,v2=start(db);require(v1['pin']['group_id']==v2['pin']['group_id']);require(not exchange(s1,'close')['close']['reclaimed']);finish(s1);require(counts(db)['leases']==1 and counts(db)['records']==7);read_ok(s2,2,seed['roots'][2]);require(exchange(s2,'close')['close']['reclaimed']);finish(s2);done('shared_close',db)
    db,_=fresh('shared_death');s1,_=start(db);s2,_=start(db);value(db,'unbind-all');finish(s1,kill=True);g=gc(db);held=counts(db);require(g['reaped_leases']==1 and held=={'records':7,'edges':6,'bindings':0,'leases':1});require(exchange(s2,'close')['close']['reclaimed']);finish(s2);done('shared_death',db,{'surviving_owner':held})
    for kind in ('binding','edge'):
        name='retained_by_'+kind;db,_=fresh(name);s,v=start(db);value(db,'retain-group','--root',v['pin']['group_id'],'--kind',kind);value(db,'unbind-all');require(not exchange(s,'close')['close']['reclaimed']);finish(s);gc(db);require(counts(db)['records']==(7 if kind=='binding' else 8));done(name,db)
    for fault in ('after_group_record','after_lockfile','after_group_lease','after_group_commit','after_group_release','during_group_reclaim'):
        db,_=fresh(fault);args=['bench','--mode','group','--count',3] if fault in ('after_group_release','during_group_reclaim') else ['serve']
        call(db,args[0],*args[1:],expect=70,env={'PBE_SLICE_FAILPOINT':fault});before=counts(db)
        committed=fault in ('after_group_commit','after_group_release','during_group_reclaim');require(before['records']==(7 if committed else 6));require(before['leases']==(1 if fault=='after_group_commit' else 0))
        require(before['edges']==(6 if committed else 3));done(fault,db,{'before_recovery':before})
    data.update(status='pass',checks=checks);write(out/'result.json',data);print(json.dumps({'status':'pass','cases':len(data['cases']),'checks':checks}))
except BaseException as e:
    data.update(status='failed',checks=checks,error=repr(e));write(out/'result.json',data);raise
finally:
    for s in list(active):finish(s,kill=True)
