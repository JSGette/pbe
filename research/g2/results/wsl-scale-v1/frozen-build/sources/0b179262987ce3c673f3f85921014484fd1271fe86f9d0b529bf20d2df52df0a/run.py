"""Finite real-worker lifecycle and separately scheduled throughput campaign."""
import argparse,copy,datetime,json,os,shutil,sqlite3,subprocess,sys,time,traceback
from pathlib import Path
import psutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'));sys.path.insert(0,str(ROOT/'research'))
from measure import Runner,sha
from check import assert_exact
from accounting.run import outputs
from prepare import snapshot
M=1024**2
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def write(path,value):path.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n')

class Campaign:
    def __init__(self,a):
        self.out=Path(a.output).resolve();self.out.mkdir(parents=True,exist_ok=False)
        self.scratch=Path(a.scratch).resolve();self.scratch.mkdir(parents=True,exist_ok=False)
        self.build=Path(a.build).resolve();build=load(self.build);assert build['status']=='pass'
        self.exe=build['supervisor']['path'];self.worker=build['worker']['path']
        assert sha(self.exe)==build['supervisor']['sha256'] and sha(self.worker)==build['worker']['sha256']
        self.runner=Runner(self.worker,self.out)
        prior=Path(a.prior_study).resolve();study=load(prior/'study.json');assert study['status']=='pass'
        graph=next(g for g in study['graphs'] if g['files']==1000);argv=graph['consume']['argv']
        original=Path(argv[argv.index('--db')+1]);self.context=argv[argv.index('--context')+1];self.db=self.scratch/'graph.db'
        with sqlite3.connect(original) as src,sqlite3.connect(self.db) as dst:src.backup(dst)
        for name in ('manifest-1000.json','oracle-1000.json'):shutil.copyfile(prior/name,self.out/name)
        self.provider=load(self.out/'oracle-1000.json')['providers']['bundle']
        self.hashes={k:v for k,v in load(self.out/'manifest-1000.json').items() if k.startswith('inputs/')}
        self.inputs={'build':str(self.build),'build_sha256':sha(self.build),'supervisor':build['supervisor'],'worker':build['worker'],'sources':snapshot(self.out),'prior_study':str(prior/'study.json'),'prior_study_sha256':sha(prior/'study.json'),'backup_source':str(original),'backup_sha256':sha(self.db),'manifest_sha256':sha(self.out/'manifest-1000.json'),'oracle_sha256':sha(self.out/'oracle-1000.json'),'phase':a.phase}
        write(self.out/'inputs.json',self.inputs)
        self.cases=[]
    def spec(self,name,total=8*M,jobs=4):
        return {'total_bytes':total,'record_bytes':2*M,'sqlite_bytes':2*M,'timeout_ms':120000,'jobs':[{'db':str(self.db),'context':self.context,'label':'//:bundle','out':str(self.scratch/f'{name}-job-{i}')} for i in range(jobs)]}
    def batch(self,name,spec=None,*,total=8*M,expect=0,fault=None,worker=None,raw=None,peak=None,extra_args=(),env=None,after_spawn=None):
        spec=self.spec(name,total) if spec is None else spec
        case=self.out/'cases'/name;case.mkdir(parents=True,exist_ok=False)
        request=case/'request.json';write(request,spec)
        if raw is not None:request.write_text(raw,encoding='utf-8',newline='\n')
        cancel=self.scratch/(name+'-cancel');argv=[self.exe,'--worker',worker or self.worker,'--request',str(request),'--logs',str(case/'children')]
        if fault=='cancel':argv+=['--cancel-file',str(cancel)]
        argv+=list(map(str,extra_args))
        self.runner.log({'kind':'batch_started','name':name,'argv':argv,'request_sha256':sha(request),'fault':fault,'environment_override':env or {}})
        intervention=None;start=time.perf_counter_ns()
        with (case/'stdout.txt').open('wb') as stdout,(case/'stderr.txt').open('wb') as stderr:
            process=subprocess.Popen(argv,stdout=stdout,stderr=stderr,stdin=subprocess.DEVNULL,env={**os.environ,**(env or {})})
            try:
                if after_spawn:intervention=after_spawn(process,case)
                if fault in ('cancel','kill'):
                    deadline=time.monotonic()+30
                    while time.monotonic()<deadline:
                        text=(case/'stdout.txt').read_text(encoding='utf-8')
                        events=[json.loads(line) for line in text[:text.rfind('\n')+1].splitlines()]
                        spawned=[e for e in events if e['event']=='spawned']
                        if len(spawned)>=2:
                            if fault=='cancel':cancel.write_text('cancel\n',encoding='utf-8',newline='\n');intervention={'kind':'cancel_file','path':str(cancel)}
                            else:
                                event=spawned[0];child=psutil.Process(event['pid'])
                                assert child.ppid()==process.pid and Path(child.exe()).resolve()==Path(self.worker).resolve()
                                intervention={'kind':'kill_owned_child','pid':child.pid,'parent_pid':process.pid,'create_time':child.create_time(),'exe':child.exe(),'spawn_event':event}
                                child.kill()
                            self.runner.log({'kind':'intervention','name':name,**intervention});break
                        assert process.poll() is None,'supervisor exited before intervention'
                        time.sleep(.005)
                    assert intervention,'intervention deadline'
                code=process.wait(timeout=180)
            except BaseException:
                if process.poll() is None:
                    for child in psutil.Process(process.pid).children(recursive=True):
                        try:child.kill()
                        except psutil.NoSuchProcess:pass
                    process.kill();process.wait(timeout=30)
                raise
        wall=time.perf_counter_ns()-start
        stdout=(case/'stdout.txt').read_text(encoding='utf-8');stderr=(case/'stderr.txt').read_text(encoding='utf-8')
        events=[json.loads(line) for line in stdout.splitlines()]
        row={'name':name,'argv':argv,'exit_code':code,'process_wall_ns':wall,'intervention':intervention,'request_sha256':sha(request),'stdout_sha256':sha(case/'stdout.txt'),'stderr_sha256':sha(case/'stderr.txt'),'events':events,'children':[]}
        self.runner.log({'kind':'batch_finished',**row});write(case/'receipt.json',row)
        assert code==expect,(name,code,stderr)
        if events:
            final=events[-1];assert final['event']=='finished' and final['budget']['used']==0
            assert final['budget']['peak']<=spec['total_bytes'] and final['spawned']==final['reaped']
            assert final['status']==('pass' if expect==0 else 'failed')
            if peak is not None:assert final['peak_active']==peak,(name,final)
            for event in events:
                if event['event']!='reaped':continue
                index=event['index'];child_dir=case/'children';entry={'index':index,'success':event['success'],**{s+'_sha256':sha(child_dir/f'{index}.{s}.txt') for s in ('stdout','stderr')}}
                if event['success']:
                    value=load(child_dir/f'{index}.stdout.txt');assert_exact(value)
                    memory=value['shared_memory'];assert memory['root_after_release']['used']==memory['records_after_close']['used']==memory['sqlite_after_close']==0
                    assert memory['root_before_release']['limit']==spec['record_bytes']+spec['sqlite_bytes'] and memory['records_after_close']['limit']==spec['record_bytes'] and memory['active_hard_limit']==spec['sqlite_bytes']
                    assert memory['sqlite_peak']<=spec['sqlite_bytes'] and memory['records_after_close']['peak']<=spec['record_bytes']
                    assert not value['result']['accounting']['allocation_probe_enabled']
                    outputs(Path(spec['jobs'][index]['out']),self.provider,self.hashes)
                    entry['value']=value;entry['output_parity']=True
                row['children'].append(entry)
        else:assert expect==1 and stderr
        row['validated']=True;write(case/'receipt.json',row);self.cases.append(row)
        self.runner.log({'kind':'batch_validated','name':name,'receipt_sha256':sha(case/'receipt.json')})
        print(json.dumps({'case':name,'exit':code,'wall_s':round(wall/1e9,3),'status':'pass'}),flush=True)
        return row
    def recovery(self):
        gc=self.runner.call(['gc','--db',self.db]);counts=self.runner.call(['counts','--db',self.db]);assert counts['value']['leases']==0
        replay=self.batch('recovery',self.spec('recovery',jobs=1),peak=1)
        return {'gc':gc,'counts':counts,'case':replay['name']}

def check(c):
    for cap,peak in [(4,1),(8,2),(16,4),(10,2)]:c.batch(f'cap-{cap}',total=cap*M,peak=peak)
    invalid=[('zero-total',{'total_bytes':0}),('overflow',{'record_bytes':2**64-1}),('too-small',{'total_bytes':4*M-1}),('zero-record',{'record_bytes':0}),('tiny-sql',{'sqlite_bytes':65535}),('huge-sql',{'sqlite_bytes':2**64-1}),('zero-timeout',{'timeout_ms':0}),('empty',{'jobs':[]}),('unknown',{'surprise':True})]
    for name,change in invalid:
        spec=c.spec(name);spec.update(change);row=c.batch(name,spec,expect=1);assert not row['events']
    spec=c.spec('duplicate');spec['jobs'][1]['out']=spec['jobs'][0]['out'];assert not c.batch('duplicate',spec,expect=1)['events']
    spec=c.spec('existing');Path(spec['jobs'][0]['out']).mkdir();assert not c.batch('existing',spec,expect=1)['events']
    assert not c.batch('oversized',expect=1,raw=' '*1048577)['events']
    bad=c.scratch/'not-an-executable';bad.write_text('not executable\n',encoding='utf-8',newline='\n');bad.chmod(0o700)
    c.batch('spawn-failed',worker=str(bad),expect=1)
    spec=c.spec('child-failed');spec['jobs'][1]['context']='missing-context';c.batch('child-failed',spec,expect=1)
    spec=c.spec('timeout');spec['timeout_ms']=1;c.batch('timeout',spec,expect=1)
    c.batch('cancel',expect=1,fault='cancel');c.batch('kill',expect=1,fault='kill')
    return {'recovery':c.recovery()}
def benchmark(c,a):
    correctness=Path(a.correctness).resolve();proof=load(correctness);assert proof['status']=='pass'
    prior=load(correctness.parent/'inputs.json');assert prior['supervisor']==c.inputs['supervisor'] and prior['worker']==c.inputs['worker']
    rotations=[]
    for iteration in range(5):
        order=[4,8,16];order=order[iteration%3:]+order[:iteration%3]
        names=[]
        for cap in order:
            name=f'rotation-{iteration}-cap-{cap}';c.batch(name,total=cap*M,peak=cap//4);names.append(name)
        rotations.append({'index':iteration,'order_mib':order,'cases':names})
    return {'correctness_sha256':sha(correctness),'rotations':rotations}
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['check','benchmark']);p.add_argument('--build',required=True);p.add_argument('--prior-study',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);p.add_argument('--correctness');a=p.parse_args()
    c=Campaign(a)
    try:
        details=check(c) if a.phase=='check' else benchmark(c,a)
        write(c.out/(a.phase+'.json'),{'status':'pass','phase':a.phase,'cases':[x['name'] for x in c.cases],**details})
    except BaseException:
        (c.out/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8',newline='\n');raise
if __name__=='__main__':main()
