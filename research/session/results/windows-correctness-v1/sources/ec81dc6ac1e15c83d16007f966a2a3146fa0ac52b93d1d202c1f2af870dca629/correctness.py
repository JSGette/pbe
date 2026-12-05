"""Native multiprocess lifetime/admission tests with append-only IPC receipts."""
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
scratch=Path(a.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False);bp=Path(a.build).resolve();build=load(bp)
assert build['status']=='pass' and sha(build['binary']['path'])==build['binary']['sha256']
shutil.copytree(bp.parent,out/'build');r=Runner(build['binary']['path'],out/'native');active=[];checks=0
data={'status':'running','host':a.host,'build_sha256':sha(bp),'binary':build['binary'],'sources':{},'cases':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md',ROOT/'research/slice/measure.py']:
    h=sha(path);dest=out/'sources'/h/path.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);data['sources'][path.relative_to(ROOT).as_posix()]=h
def require(value):
    global checks
    assert value;checks+=1
def call(db,command,*args,**kwargs):return r.call([command,'--db',db,*args],**kwargs)
def value(db,command,*args):return call(db,command,*args)['value']['value']
def counts(db):return value(db,'counts')
def gc(db):return value(db,'gc')
def fresh(name):
    db=scratch/name/'graph.db';seed=value(db,'seed')
    expected=[]
    for version in (1,2):
        child=identity('blob',f'child-{version}'.encode(),[])
        raw=json.dumps({'context':'session-context','label':'//:session','version':version},sort_keys=True,separators=(',',':')).encode()
        expected.append(identity('target',raw,[child]))
    require(seed['roots']==expected);return db,seed
def start(db,count=1024):
    argv=[r.exe,'serve','--db',str(db),'--count',str(count)];ident=uuid.uuid4().hex
    r.log({'kind':'session_start','id':ident,'argv':argv});proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    s=(proc,ident);active.append(s);v=receive(s);require(v['event']=='held');return s,v
def receive(s):
    proc,ident=s;raw=r.line(proc);require(bool(raw));v=json.loads(raw);r.log({'kind':'session_stdout','id':ident,'raw':raw.decode(),'value':v});return v
def send(s,instruction):
    proc,ident=s;r.log({'kind':'session_stdin','id':ident,'text':instruction});proc.stdin.write((instruction+'\n').encode());proc.stdin.flush()
def exchange(s,instruction):send(s,instruction);return receive(s)
def finish(s,kill=False):
    proc,ident=s
    if kill:proc.kill()
    proc.stdin.close();code=proc.wait(timeout=30);stdout=proc.stdout.read().decode();stderr=proc.stderr.read().decode(errors='replace')
    r.log({'kind':'session_finish','id':ident,'killed':kill,'exit_code':code,'stdout':stdout,'stderr':stderr});active.remove(s)
    require(code!=0 if kill else code==0)
def read_ok(s,root):
    v=exchange(s,'read');require(v['event']=='read' and v['root']==root)
    require(v['lookup']['sql_access']=={'reads':{'bindings':4,'records':4},'writes':{},'denied':0});return v
def reject(s,message):
    v=exchange(s,'read');require(v['event']=='rejected' and message in v['error']);finish(s)
def tidy(db):
    value(db,'unbind');gc(db);c=counts(db);require(all(x==0 for x in c.values()))
    require(not list(db.with_suffix('.leases').iterdir()))
    con=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True)
    require(con.execute('PRAGMA integrity_check').fetchall()==[('ok',)]);require(con.execute('PRAGMA foreign_key_check').fetchone() is None);con.close()
def done(name,db,extra=None):
    tidy(db);data['cases'].append({'name':name,'status':'pass','checks_so_far':checks,'detail':extra});write(out/'result.json',data);print(name,'pass',flush=True)
try:
    for instruction in ('close','drop'):
        name='ordinary_'+instruction;db,seed=fresh(name);s,first=start(db);read_ok(s,seed['roots'][0]);require(exchange(s,instruction)['event']==('closed' if instruction=='close' else 'dropped'));finish(s);require(counts(db)['leases']==0);done(name,db)
    db,seed=fresh('request_cap');s,_=start(db,2);read_ok(s,seed['roots'][0]);reject(s,'budget exhausted');require(counts(db)['leases']==0);done('request_cap',db)
    db,_=fresh('invalid_limit');row=call(db,'serve','--count',1025,expect=1);require('1..1024' in row['stderr']);require(counts(db)['leases']==0);done('invalid_limit',db)
    db,_=fresh('maximum_limit');v=value(db,'bench','--mode','session','--count',1024);require(v['record_reads']==1024 and len(v['release_ns'])==1);done('maximum_limit',db)
    db,_=fresh('missing_context');row=call(db,'serve','--context','absent',expect=1);require('exact miss' in row['stderr']);done('missing_context',db)
    for command in ('revoke','unbind'):
        name='admission_'+command;db,seed=fresh(name);s,_=start(db);value(db,command);gc(db)
        require(counts(db)['records']==2 and counts(db)['leases']==1)
        row=call(db,'serve',expect=1);require('exact miss' in row['stderr']);reject(s,'exact miss');require(counts(db)['leases']==0);done(name,db)
    db,seed=fresh('rebound_root');s,_=start(db);value(db,'rebind','--root',seed['roots'][1]);reject(s,'root changed');v=value(db,'bench','--mode','session','--count',2);require(v['root']==seed['roots'][1]);done('rebound_root',db)
    db,seed=fresh('corrupt_record');s,_=start(db);value(db,'corrupt','--root',seed['roots'][0]);reject(s,'integrity/type');require(counts(db)['leases']==0);done('corrupt_record',db)
    db,seed=fresh('admitted_unbind_gc');s,_=start(db);require(exchange(s,'read-paused')['event']=='admitted');value(db,'unbind');g=gc(db)
    require(counts(db)['records']==2 and counts(db)['leases']==1 and g['reaped_leases']==0)
    v=exchange(s,'continue');require(v['event']=='read' and v['root']==seed['roots'][0]);reject(s,'exact miss');done('admitted_unbind_gc',db,{'admitted_read_survived_unbind_gc':True})
    db,_=fresh('cancel_after_admission');s,_=start(db);require(exchange(s,'read-paused')['event']=='admitted');v=exchange(s,'cancel');require(v['event']=='rejected' and 'barrier cancelled' in v['error']);finish(s);require(counts(db)['leases']==0);done('cancel_after_admission',db)
    db,_=fresh('kill_committed_owner');s,_=start(db);value(db,'unbind');finish(s,kill=True);require(counts(db)['leases']==1);g=gc(db);require(g['reaped_leases']==1 and counts(db)['records']==0);done('kill_committed_owner',db)
    db,_=fresh('kill_before_commit');row=call(db,'serve',expect=70,env={'PBE_SLICE_FAILPOINT':'after_lockfile'});require(counts(db)['leases']==0);require(len(list(db.with_suffix('.leases').iterdir()))==1);done('kill_before_commit',db)
    db,seed=fresh('two_owners');s1,_=start(db);s2,_=start(db);value(db,'unbind');finish(s1,kill=True);g=gc(db)
    require(g['reaped_leases']==1 and counts(db)['leases']==1 and counts(db)['records']==2)
    require(exchange(s2,'close')['event']=='closed');finish(s2);done('two_owners',db)
    db,seed=fresh('concurrent_gc_reads');s,_=start(db)
    for round in range(3):
        argv=[r.exe,'gc','--db',str(db)];ident=uuid.uuid4().hex;r.log({'kind':'gc_overlap_start','id':ident,'argv':argv});proc=subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        for _ in range(100):read_ok(s,seed['roots'][0])
        stdout,stderr=proc.communicate(timeout=30);r.log({'kind':'gc_overlap_finish','id':ident,'exit_code':proc.returncode,'stdout':stdout.decode(),'stderr':stderr.decode()})
        require(proc.returncode==0 and json.loads(stdout)['value']['reaped_leases']==0)
    require(exchange(s,'close')['event']=='closed');finish(s);done('concurrent_gc_reads',db)
    data.update(status='pass',checks=checks);write(out/'result.json',data);print(json.dumps({'status':'pass','cases':len(data['cases']),'checks':checks}))
except BaseException as e:
    data.update(status='failed',error=repr(e),checks=checks);write(out/'result.json',data);raise
finally:
    for s in list(active):finish(s,kill=True)
