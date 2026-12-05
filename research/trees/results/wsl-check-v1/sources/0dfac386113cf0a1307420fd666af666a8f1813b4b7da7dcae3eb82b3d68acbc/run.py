"""Finite CAS-native action campaigns; all raw receipts are immutable per run."""
import argparse,copy,hashlib,json,os,platform,shutil,sqlite3,statistics,struct,subprocess,sys,time
from pathlib import Path
import psutil
from prepare import snapshot
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,sort_keys=True),encoding='utf-8',newline='\n')
def node(name,deps=(),sources=('inputs/a',),flavor=None):return dict(id=name,deps=list(deps),sources=list(sources),flavor=flavor or name)
def small():
    return {'nodes':[node('a'),node('b',sources=('inputs/b',)),node('c',('a',)),node('d',('a','b')),node('e',('c','d')),node('unused',sources=('inputs/u',))], 'roots':['a','b','c','d','e']}
def large():
    nodes=[node(f'n{i:03}',() if i<32 else ('n062',) if i==63 else (f'n{(i-32)*2:03}',f'n{(i-32)*2+1:03}'),sources=(f'inputs/{i%8}',)) for i in range(64)]
    return {'nodes':nodes,'roots':[n['id'] for n in nodes]}
def expected(plan,workspace):
    done={};nodes={n['id']:n for n in plan['nodes']}
    def visit(name):
        if name in done:return done[name]
        n=nodes[name];flavor=n['flavor'].encode();h=hashlib.sha256(b'PBE-action-tool/v1\0'+struct.pack('<Q',len(flavor))+flavor)
        values=[(workspace/p).read_bytes() for p in n['sources']]+[visit(d) for d in n['deps']]
        for value in values:h.update(struct.pack('<Q',len(value)));h.update(hashlib.sha256(value).hexdigest().encode())
        done[name]=h.hexdigest().encode()+b'\n';return done[name]
    for name in plan['roots']:visit(name)
    return {name:hashlib.sha256(value).hexdigest() for name,value in done.items()}
def events(path):
    result=[]
    for line in Path(path).read_text(encoding='utf-8',errors='replace').splitlines():
        try:result.append(json.loads(line))
        except json.JSONDecodeError:pass
    return result
def live(identity):
    try:
        p=psutil.Process(identity['pid']);return p.create_time()==identity['created'] and p.is_running() and p.status()!=psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:return False
def identity(p):return {'pid':p.pid,'created':p.create_time()}

class Campaign:
    def __init__(self,a):
        self.a=a;self.out=Path(a.output).resolve();self.out.mkdir(parents=True,exist_ok=False)
        self.work=Path(a.work).resolve();self.work.mkdir(parents=True,exist_ok=False)
        self.build=json.loads(Path(a.build).read_text());assert self.build['status']=='pass'
        self.data={'host':platform.platform(),'mode':a.mode,'build':str(Path(a.build).resolve()),'build_sha256':sha(a.build),'binaries':{mode:self.build[mode] for mode in ('normal','probe')},'sources':snapshot(self.out),'cases':[],'oracles':[],'assertions':[]}
        for mode in ('normal','probe'):
            for value in self.build[mode].values():assert sha(value['path'])==value['sha256']
        for path in [HERE/'action_fixture.bzl']:
            digest=sha(path);target=self.out/'sources'/digest/path.name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes());self.data['sources'][path.relative_to(ROOT).as_posix()]=digest
        self.flush()
    def flush(self):save(self.out/'campaign.json',self.data)
    def check(self,name,value):
        self.data['assertions'].append({'name':name,'pass':bool(value)});self.flush();assert value,name
    def fixture(self,name,plan=None,mode='normal',overrides=None):
        plan=copy.deepcopy(plan or small());folder=self.work/name;folder.mkdir();ws=folder/'workspace';ws.mkdir()
        for source in sorted({s for n in plan['nodes'] for s in n['sources']}):
            path=ws/source;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((overrides or {}).get(source,(source+'\n').encode()*32))
        tool=ws/('tool.exe' if os.name=='nt' else 'tool');shutil.copy2(self.build[mode]['worker']['path'],tool)
        manifest=ws/'plan.json';save(manifest,plan)
        return {'folder':folder,'ws':ws,'tool':tool,'plan_path':manifest,'plan':plan,'expected':expected(plan,ws),'cas':folder/'cas'}
    def db(self,cas):
        path=cas/'control/actions.db'
        if not path.exists():return {}
        with sqlite3.connect(path) as db:
            return {table:[dict(zip([c[0] for c in cursor.description], [v.decode() if isinstance(v,bytes) else v for v in row])) for row in cursor] for table in ('plans','results','attempts') for cursor in [db.execute('SELECT * FROM '+table+' ORDER BY 1')]}
    def batch(self,name,f,context=None,mode='normal',jobs=2,timeout=30000,pause=None,kill=False,default=False,expected_exit=0,source_root=None):
        folder=self.out/'cases'/name;folder.mkdir(parents=True,exist_ok=False);stdout=folder/'stdout.jsonl';stderr=folder/'stderr.txt'
        cas=f['folder']/'.pbe-cas' if default else f['cas'];argv=[self.build[mode]['supervisor']['path']]
        if not default:argv+=['--cas',str(cas)]
        argv+=['--jobs',str(jobs),'--timeout-ms',str(timeout)]
        if context:argv+=['--context',context]
        elif source_root:argv+=['--source-root',source_root,'--plan','plan.json','--tool',f['tool'].name]
        else:argv+=['--plan',str(f['plan_path']),'--workspace',str(f['ws']),'--tool',str(f['tool'])]
        env=os.environ.copy();markers=folder/'markers'
        if pause:markers.mkdir();env.update(PBE_LIFETIME_PAUSE=pause,PBE_LIFETIME_MARKERS=str(markers))
        before={p.name:(p.stat().st_size,p.stat().st_mtime_ns) for p in (cas/'blobs').glob('*')} if cas.exists() else {}
        start=time.perf_counter();intervention=None
        with stdout.open('wb') as out,stderr.open('wb') as err:
            p=subprocess.Popen(argv,cwd=f['folder'],env=env,stdout=out,stderr=err)
            try:
                if kill:
                    deadline=time.monotonic()+45;seen=[];children=[]
                    while time.monotonic()<deadline:
                        if p.poll() is not None:raise AssertionError('parent exited before intervention')
                        seen=list(markers.glob('*.json')) if pause else [e for e in events(stdout) if e['event']=='spawned']
                        if seen:
                            children=[identity(child) for child in psutil.Process(p.pid).children() if child.is_running() and child.status()!=psutil.STATUS_ZOMBIE]
                            if pause or children:break
                        time.sleep(.002)
                    assert seen and (pause or children),'missing deterministic/live-child window'
                    intervention={'kind':'parent-kill','point':pause or 'normal-live-child','parent':identity(psutil.Process(p.pid)),'children':children,'markers':[{'path':str(x),'sha256':sha(x),'data':json.loads(x.read_text())} for x in seen] if pause else []}
                    if pause=='actions-after-output':assert any(x['pid']==intervention['markers'][0]['data']['pid'] for x in children),'CAS publication must pause in the live leaf'
                    p.kill();p.wait(timeout=15)
                    deadline=time.monotonic()+10
                    while any(live(x) for x in children) and time.monotonic()<deadline:time.sleep(.01)
                    intervention['children_still_live']=[x for x in children if live(x)];assert not intervention['children_still_live']
                elif self.a.mode=='benchmark':p.wait()  # blocking OS wait; no timeout-poll quantization in timings
                else:p.wait(timeout=180)
            except BaseException:
                if p.poll() is None:p.kill();p.wait(timeout=15)
                raise
        wall=time.perf_counter()-start;ev=events(stdout);finished=next((x for x in ev if x['event']=='finished'),None);sealed=next((x for x in ev if x['event']=='plan_sealed'),None)
        after={p.name:(p.stat().st_size,p.stat().st_mtime_ns) for p in (cas/'blobs').glob('*')} if cas.exists() else {}
        state=self.db(cas);save(folder/'db.json',state)
        receipt={'name':name,'argv':argv,'cwd':str(f['folder']),'env_probe':{k:v for k,v in env.items() if k.startswith('PBE_LIFETIME_')},'exit_code':p.returncode,'wall_seconds':wall,'cas':str(cas),'context':sealed['context'] if sealed else None,'finished':finished,'intervention':intervention,'expected':f['expected'],'cas_objects_before':before,'cas_objects_after':after,'cas_layout':sorted(p.name for p in cas.iterdir()) if cas.exists() else [],'cwd_layout':sorted(p.name for p in f['folder'].iterdir()),'files':{x:sha(folder/x) for x in ('stdout.jsonl','stderr.txt','db.json')}}
        if finished:
            receipt['node_objects']={name:{'sha256':sha(cas/'blobs'/(value['digest']+'.blob')),'bytes':(cas/'blobs'/(value['digest']+'.blob')).read_text()} for name,value in finished['nodes'].items()}
            assert {name:value['sha256'] for name,value in receipt['node_objects'].items()}==f['expected']
            receipt['root_objects']={name:{'path':str(cas/'blobs'/(digest+'.blob')),'sha256':sha(cas/'blobs'/(digest+'.blob')),'bytes':(cas/'blobs'/(digest+'.blob')).read_text()} for name,digest in finished['roots'].items()}
            assert {k:v['digest'] for k,v in finished['nodes'].items()}==f['expected']
            assert finished['artifact_store']=='cas' and finished['local_ac']=='enabled' and finished['materialized_output_bytes']==0
            assert all(x['sha256']==finished['roots'][name] for name,x in receipt['root_objects'].items())
            assert set(p.name for p in cas.iterdir())=={'control','incoming','blobs'}
            assert not any((f['folder']/name).exists() for name in ('out','output-base','bazel-out','bazel-bin'))
        save(folder/'receipt.json',receipt);self.data['cases'].append({'name':name,'receipt':str((folder/'receipt.json').relative_to(self.out)),'sha256':sha(folder/'receipt.json')});self.flush()
        if expected_exit==0:self.check(name+' succeeded',p.returncode==0 and finished is not None)
        else:self.check(name+' rejected/killed',p.returncode!=0 and finished is None)
        print(json.dumps({'case':name,'exit':p.returncode,'seconds':wall,'executed':finished and finished['executed']}),flush=True)
        return receipt
    def quarantine(self,f):
        source=f['ws'].resolve();target=f['folder']/'quarantined';assert source.is_relative_to(self.work) and target.is_relative_to(self.work)
        source.rename(target);assert not f['ws'].exists();self.check('original workspace quarantined',not f['tool'].exists() and not f['plan_path'].exists())
    def oracle(self,name,f):
        folder=self.out/'oracles'/name;folder.mkdir(parents=True);ws=f['ws'];(ws/'MODULE.bazel').write_text('',encoding='utf-8')
        shutil.copyfile(HERE/'action_fixture.bzl',ws/'action_fixture.bzl')
        build=['load(":action_fixture.bzl", "fixture_action")']
        for n in f['plan']['nodes']:
            build.append('fixture_action(name=%s, srcs=%s, deps=%s, flavor=%s, tool=%s)'%(json.dumps(n['id']),json.dumps(n['sources']),json.dumps([':'+x for x in n['deps']]),json.dumps(n['flavor']),json.dumps(':'+f['tool'].name)))
        (ws/'BUILD.bazel').write_text('\n'.join(build)+'\n',encoding='utf-8',newline='\n')
        argv=[str(Path(self.a.bazel).resolve()),'--ignore_all_rc_files','--output_user_root='+str(f['folder']/'bazel-state'),'--batch','build',*['//:'+x for x in f['plan']['roots']],'--lockfile_mode=off','--noshow_progress','--color=no','--curses=no','--remote_cache=','--disk_cache=','--jobs=2','--spawn_strategy=standalone']
        start=time.perf_counter();r=subprocess.run(argv,cwd=ws,capture_output=True,timeout=240)
        (folder/'stdout.txt').write_bytes(r.stdout);(folder/'stderr.txt').write_bytes(r.stderr)
        receipt={'argv':argv,'cwd':str(ws),'exit_code':r.returncode,'wall_seconds':time.perf_counter()-start,'bazel_sha256':sha(self.a.bazel),'files':{x:sha(folder/x) for x in ('stdout.txt','stderr.txt')},'expected':f['expected']}
        if r.returncode==0:receipt['outputs']={name:{'sha256':sha(ws/'bazel-bin'/(name+'.out')),'bytes':(ws/'bazel-bin'/(name+'.out')).read_text()} for name in f['expected']}
        save(folder/'receipt.json',receipt);self.data['oracles'].append({'name':name,'receipt':str((folder/'receipt.json').relative_to(self.out)),'sha256':sha(folder/'receipt.json')});self.flush();r.check_returncode()
        self.check('actual Bazel byte oracle '+name,{n:x['sha256'] for n,x in receipt['outputs'].items()}==f['expected']);return receipt

def check(c):
    oracle=c.fixture('oracle');c.oracle('diamond',oracle)
    base=c.fixture('baseline');cold=c.batch('cold',base);c.check('only reachable nodes run',cold['finished']['executed']==5)
    c.quarantine(base);warm=c.batch('source-free-warm',base,context=cold['context']);c.check('warm AC no execution or artifact rewrite',warm['finished']['executed']==0 and warm['cas_objects_before']==warm['cas_objects_after'])
    for name,change,count in [('source-edit','source',4),('env-edit','env',2),('tool-relocation','same',0),('tool-byte-edit','tool',5)]:
        f=c.fixture(name,overrides={'inputs/a':b'edited\n'} if change=='source' else None);f['cas']=base['cas']
        if change=='env':f['plan']['nodes'][2]['flavor']='changed';save(f['plan_path'],f['plan']);f['expected']=expected(f['plan'],f['ws'])
        if change=='tool':
            with f['tool'].open('ab') as stream:stream.write(b'PBE semantic tool identity experiment\n')
        r=c.batch(name,f);c.check(name+' exact execution count',r['finished']['executed']==count)
    f=c.fixture('default');r=c.batch('default-location',f,default=True);r2=c.batch('default-ac-warm',f,context=r['context'],default=True);c.check('default local AC survives process',r2['finished']['executed']==0)
    p={'nodes':[node('one',flavor='same'),node('two',flavor='same'),node('unused')],'roots':['one','two']};f=c.fixture('coalesce',p);r=c.batch('coalesce',f);c.check('same key coalesced and unrelated root skipped',r['finished']['executed']==1 and r['finished']['cache_hits']==1)
    for kind in ('cycle','unknown','escape','duplicate','extra','oversize','jobs'):
        f=c.fixture('invalid-'+kind);p=f['plan']
        if kind=='cycle':p['nodes'][0]['deps']=['e']
        elif kind=='unknown':p['nodes'][0]['deps']=['missing']
        elif kind=='escape':p['nodes'][0]['sources']=['../escape']
        elif kind=='duplicate':p['nodes'].append(p['nodes'][0])
        elif kind=='extra':p['extra']=1
        save(f['plan_path'],p)
        if kind=='oversize':f['plan_path'].write_bytes(b' '*1048577)
        r=c.batch('invalid-'+kind,f,jobs=0 if kind=='jobs' else 2,expected_exit=1);c.check(kind+' no dispatch',not any(e['event']=='spawned' for e in events(c.out/'cases'/('invalid-'+kind)/'stdout.jsonl')))
    for kind in ('output','source','tool','plan','ac'):
        f=c.fixture('corrupt-'+kind);seed=c.batch('corrupt-'+kind+'-seed',f)
        with sqlite3.connect(f['cas']/'control/actions.db') as db:
            sealed=json.loads(db.execute('SELECT data FROM plans WHERE context=?',(seed['context'],)).fetchone()[0])
            if kind=='plan':db.execute('UPDATE plans SET data=?',(b'{}',))
            elif kind=='ac':db.execute("UPDATE results SET record_hash='broken'")
            else:
                digest=seed['finished']['roots']['a'] if kind=='output' else sealed['tool'] if kind=='tool' else sealed['sources']['inputs/a'];path=f['cas']/'blobs'/(digest+'.blob')
                if kind=='tool':path.unlink()
                else:path.write_bytes(b'corrupt')
        c.quarantine(f);r=c.batch('corrupt-'+kind+'-resume',f,context=seed['context'],expected_exit=1)
        c.check(kind+' fails before dispatch',not any(e['event']=='spawned' for e in events(c.out/'cases'/('corrupt-'+kind+'-resume')/'stdout.jsonl')))
    p={'nodes':[node('ok'),node('fail',('ok',),flavor='__fail__'),node('dependent',('fail',))],'roots':['dependent']};f=c.fixture('failed-child',p)
    r=c.batch('failed-child',f,jobs=1,expected_exit=1);state=c.db(f['cas']);c.check('failure preserves independent committed result only',len(state['results'])==1 and {x['node'] for x in state['attempts']}=={'ok','fail'})
    p['nodes'][1]['flavor']='fixed';save(f['plan_path'],p);f['expected']=expected(p,f['ws']);r=c.batch('failed-child-retry',f,jobs=1);c.check('retry reuses committed task',r['finished']['executed']==2 and r['finished']['cache_hits']==1)
    f=c.fixture('timeout',mode='probe');r=c.batch('timeout',f,mode='probe',jobs=1,timeout=100,pause='action-tool-before-output',expected_exit=1);c.check('timeout has no AC completion',not c.db(f['cas'])['results'])
    for point in ('actions-after-running','actions-after-output','actions-before-commit','actions-after-commit'):
        f=c.fixture('crash-'+point,mode='probe');r=c.batch('crash-'+point,f,mode='probe',jobs=1,pause=point,kill=True,expected_exit=1);c.quarantine(f)
        resumed=c.batch('resume-'+point,f,context=r['context'],jobs=1)
        committed=1 if point=='actions-after-commit' else 0
        c.check(point+' durable checkpoint count',resumed['finished']['executed']==5-committed and resumed['finished']['cache_hits']==committed)
        state=c.db(f['cas']);c.check(point+' no stale running attempts',all(x['state']!='running' for x in state['attempts']))
    f=c.fixture('normal-parent-kill',{'nodes':[node('a'),node('b',('a',))],'roots':['b']},overrides={'inputs/a':b'X'*(64*1024*1024)})
    r=c.batch('normal-parent-kill',f,jobs=1,kill=True,expected_exit=1);c.quarantine(f);r2=c.batch('normal-parent-resume',f,context=r['context'],jobs=1);c.check('normal parent-kill child observed',bool(r['intervention']['children']))
    c.data['status']='pass';c.flush()

def benchmark(c):
    rows=[]
    for i in range(5):
        f=c.fixture('cycle-'+str(i),large());cold=c.batch(f'{i}-cold',f);warm=c.batch(f'{i}-warm',f,context=cold['context'])
        edit=c.fixture('edit-'+str(i),large(),overrides={'inputs/0':b'changed\n'*32});edit['cas']=f['cas'];changed=c.batch(f'{i}-edit',edit)
        invalidated=sum(digest!=edit['expected'][name] for name,digest in f['expected'].items())
        c.check('64 actions cold/warm/edit counts '+str(i),[x['finished']['executed'] for x in (cold,warm,changed)]==[64,0,invalidated])
        c.check('warm has no CAS writes '+str(i),warm['cas_objects_before']==warm['cas_objects_after'])
        rows.append({k:r['wall_seconds'] for k,r in [('cold',cold),('warm',warm),('edit',changed)]})
    c.data['timing']={k:{'median':statistics.median(r[k] for r in rows),'min':min(r[k] for r in rows),'max':max(r[k] for r in rows),'samples':[r[k] for r in rows]} for k in ('cold','warm','edit')};c.data['status']='pass';c.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--build',required=True);p.add_argument('--output',required=True);p.add_argument('--work',required=True);p.add_argument('--bazel',required=True);p.add_argument('--mode',choices=['check','benchmark'],required=True);a=p.parse_args();c=Campaign(a)
    (check if a.mode=='check' else benchmark)(c)
if __name__=='__main__':main()
