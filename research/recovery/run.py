"""Parent-death faults, fenced replay and separate normal cost pairs."""
import argparse,ctypes,importlib.util,json,os,subprocess,sys,time,traceback
from pathlib import Path
import psutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
from prepare import snapshot
spec=importlib.util.spec_from_file_location('worker_harness',ROOT/'research/workers/run.py');workers=importlib.util.module_from_spec(spec);spec.loader.exec_module(workers)
load=workers.load;write=workers.write;sha=workers.sha;M=workers.M

def events(path):
    text=path.read_text(encoding='utf-8');return [json.loads(x) for x in text[:text.rfind('\n')+1].splitlines()]
def state(process):
    try:
        if not process.is_running():return 'gone'
        return process.status()
    except psutil.NoSuchProcess:return 'gone'
def dead(process):return state(process) in ('gone',psutil.STATUS_ZOMBIE,psutil.STATUS_DEAD)
def identity(process):return {'pid':process.pid,'create_time':process.create_time(),'exe':process.exe(),'parent_pid':process.ppid()}

class Campaign(workers.Campaign):
    def __init__(self,a):
        original=Path(a.build).resolve();self.build_data=load(original);self.old=load(a.old_build)
        adapter=Path(a.output).resolve().with_name(Path(a.output).name+'-adapter.json');adapter.parent.mkdir(parents=True,exist_ok=True);assert not adapter.exists()
        write(adapter,{'status':'pass',**self.build_data['normal'],'original_build':str(original),'original_build_sha256':sha(original)})
        a.build=str(adapter);super().__init__(a)
        self.inputs.update(recovery_build=str(original),recovery_build_sha256=sha(original),old_build=str(Path(a.old_build).resolve()),old_build_sha256=sha(a.old_build),old_binaries={'supervisor':self.old['supervisor'],'worker':self.old['worker']})
        write(self.out/'inputs.json',self.inputs);self.faults=[]
    def batch(self,name,*args,protected=True,recover_state=None,**kw):
        extra=list(kw.pop('extra_args',()))
        if protected:extra+=['--recover-state',str(recover_state or self.scratch/(name+'-state'))]
        row=super().batch(name,*args,extra_args=extra,**kw)
        if row['events'] and row['exit_code']==0 and protected:
            generation=row['events'][0]['recovery']['generation'];assert generation>0
            assert all(child['value']['generation']==generation for child in row['children'])
        return row
    def crash(self,name,point=None,control=False):
        folder=self.out/'faults'/name;folder.mkdir(parents=True,exist_ok=False)
        request=self.spec(name);write(folder/'request.json',request)
        pair={'supervisor':self.old['supervisor'],'worker':self.old['worker']} if control else self.build_data['probe' if point else 'normal']
        for binary in pair.values():assert sha(binary['path'])==binary['sha256']
        recovery_state=self.scratch/'crash-recovery-state'
        argv=[pair['supervisor']['path'],'--worker',pair['worker']['path'],'--request',str(folder/'request.json'),'--logs',str(folder/'children')]
        if not control:argv+=['--recover-state',str(recovery_state)]
        markers=folder/'markers';markers.mkdir();env={'PBE_LIFETIME_PAUSE':point,'PBE_LIFETIME_MARKERS':str(markers)} if point else {}
        row={'name':name,'point':point,'control':control,'argv':argv,'binaries':pair,'environment_override':env,'request_sha256':sha(folder/'request.json'),'observed_children':[],'cleanup_used':False}
        def save():write(folder/'receipt.json',row)
        save();self.runner.log({'kind':'crash_started',**row});children=[];parent=None
        try:
            with (folder/'stdout.txt').open('wb') as stdout,(folder/'stderr.txt').open('wb') as stderr:
                parent=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,env={**os.environ,**env})
                root=psutil.Process(parent.pid);row['parent']=identity(root);save();deadline=time.monotonic()+30
                while True:
                    assert parent.poll() is None,('parent exited before kill',name,(folder/'stderr.txt').read_text())
                    child_list=root.children();children=[x for x in child_list if Path(x.exe()).resolve()==Path(pair['worker']['path']).resolve()]
                    marker_count=len(list(markers.glob('*.json')))
                    ready=(marker_count>=2 and len(children)>=2 if point and point.startswith('worker-') else marker_count>=1) if point else (len(children)>=2 and (control or any(p.is_file() for p in (Path(request['jobs'][0]['out'])/'files').rglob('*'))))
                    if ready:break
                    assert time.monotonic()<deadline,('pause/delivery deadline',name);time.sleep(.005)
                row['observed_children']=[identity(x) for x in children];row['markers']=[load(p) for p in markers.glob('*.json')];row['events_before_kill']=events(folder/'stdout.txt');save()
                kill_start=time.perf_counter_ns();parent.kill();row['parent_exit']=parent.wait(timeout=10)
                if control:
                    row['live_orphans']=[x.pid for x in children if not dead(x)];assert row['live_orphans'],'unprotected control inconclusive'
                    row['cleanup_used']=True
                    for child in children:
                        if not dead(child):child.kill()
                else:
                    deadline=time.monotonic()+5
                    while any(not dead(x) for x in children) and time.monotonic()<deadline:time.sleep(.005)
                    assert all(dead(x) for x in children),('protected orphan',name)
                row['stop_observation_ns']=time.perf_counter_ns()-kill_start;row['child_final_states']=[{'pid':x.pid,'state':state(x)} for x in children]
                row['events']=events(folder/'stdout.txt');assert not any(e['event']=='finished' for e in row['events'])
            row.update(stdout_sha256=sha(folder/'stdout.txt'),stderr_sha256=sha(folder/'stderr.txt'),child_logs={p.relative_to(folder).as_posix():sha(p) for p in (folder/'children').glob('*')})
            row['status']='pass';save();write(folder/'kill-receipt.json',row);self.runner.log({'kind':'crash_verified','name':name,'receipt_sha256':sha(folder/'kill-receipt.json')});self.faults.append(name)
        except BaseException:
            row['status']='failed';row['cleanup_used']=True
            if parent and parent.poll() is None:parent.kill();parent.wait(timeout=10)
            for child in children:
                if not dead(child):child.kill()
            save();raise
        gc=self.runner.call(['gc','--db',self.db]);counts=self.runner.call(['counts','--db',self.db]);assert counts['value']['leases']==0
        replay=self.batch(name+'-replay',recover_state=recovery_state,peak=2)
        row['recovery']={'gc':gc,'counts':counts,'case':replay['name']};save()
        self.runner.log({'kind':'crash_replayed','name':name,'receipt_sha256':sha(folder/'receipt.json')})
        print(json.dumps({'fault':name,'status':'pass','children':len(children),'stop_ms':round(row['stop_observation_ns']/1e6,3)}),flush=True)

def shared_lock(file):
    if os.name!='nt':
        import fcntl
        fcntl.flock(file,fcntl.LOCK_SH);return lambda:fcntl.flock(file,fcntl.LOCK_UN)
    import msvcrt
    class Overlapped(ctypes.Structure):_fields_=[('Internal',ctypes.c_size_t),('InternalHigh',ctypes.c_size_t),('Offset',ctypes.c_uint32),('OffsetHigh',ctypes.c_uint32),('hEvent',ctypes.c_void_p)]
    ov=Overlapped();handle=ctypes.c_void_p(msvcrt.get_osfhandle(file.fileno()));kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.LockFileEx.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_uint32,ctypes.POINTER(Overlapped)]
    kernel.UnlockFileEx.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_uint32,ctypes.POINTER(Overlapped)]
    assert kernel.LockFileEx(handle,1,0,0xffffffff,0xffffffff,ctypes.byref(ov)),ctypes.get_last_error()
    def unlock():assert kernel.UnlockFileEx(handle,0,0xffffffff,0xffffffff,ctypes.byref(ov)),ctypes.get_last_error()
    return unlock

def check(c):
    base=workers.check(c)
    c.crash('unprotected-control',control=True)
    for point in ['parent-before-spawn','parent-after-spawn','worker-before-generation-join','worker-after-generation-join']:c.crash(point,point)
    for i in range(3):c.crash(f'delivery-{i}')
    state_dir=c.scratch/'crash-recovery-state';file=state_dir/'generation';old_id=int(file.read_text())
    with file.open('r+b') as held:
        unlock=shared_lock(held)
        def blocked(parent,case):
            time.sleep(.2);assert parent.poll() is None and (case/'stdout.txt').stat().st_size==0
            competitor=c.batch('live-coordinator',expect=1,recover_state=state_dir)
            assert not competitor['events'] and 'coordinator already active' in (c.out/'cases/live-coordinator/stderr.txt').read_text()
            c.runner.log({'kind':'generation_fence_observed','parent_pid':parent.pid,'old_generation':old_id,'blocked_seconds':.2})
            unlock();return {'kind':'generation_fence_released','old_generation':old_id,'blocked_seconds':.2}
        fenced=c.batch('generation-fence',recover_state=state_dir,after_spawn=blocked,peak=2)
    assert fenced['events'][0]['recovery']['generation']==old_id+1
    invalid=[]
    for name,args in [('stale',['--generation-file',file,'--generation-id',old_id]),('missing-id',['--generation-file',file]),('missing-file',['--generation-id',old_id])]:
        db=c.scratch/(name+'-not-created.db');row=c.runner.call(['census','--db',db,'--memory-budget',2*M,'--cache-bytes',131072,*args],expect=1);assert not db.exists();invalid.append({'name':name,'receipt':row})
    broken=c.scratch/'broken-state';broken.mkdir();(broken/'generation').write_text('broken',encoding='utf-8')
    row=c.batch('corrupt-generation',recover_state=broken,expect=1);assert not row['events']
    return {'base':base,'faults':c.faults,'generation_invalid':invalid,'fence_case':'generation-fence'}
def benchmark(c,a):
    proof=Path(a.correctness).resolve();assert load(proof)['status']=='pass'
    old=load(proof.parent/'inputs.json');assert old['recovery_build_sha256']==c.inputs['recovery_build_sha256']
    pairs=[]
    for i in range(5):
        order=['legacy','protected'] if i%2==0 else ['protected','legacy'];names={}
        for mode in order:
            name=f'pair-{i}-{mode}';c.batch(name,protected=mode=='protected',peak=2);names[mode]=name
        pairs.append({'index':i,'order':order,'cases':names})
    return {'pairs':pairs,'correctness_sha256':sha(proof)}
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['check','benchmark']);p.add_argument('--build',required=True);p.add_argument('--old-build',required=True);p.add_argument('--prior-study',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);p.add_argument('--correctness');a=p.parse_args()
    c=Campaign(a)
    try:
        details=check(c) if a.phase=='check' else benchmark(c,a)
        write(c.out/(a.phase+'.json'),{'status':'pass','phase':a.phase,'cases':[x['name'] for x in c.cases],**details})
    except BaseException:
        (c.out/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8',newline='\n');raise
if __name__=='__main__':main()
