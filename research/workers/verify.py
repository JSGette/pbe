"""Independent replay of immutable process lifecycle and timing evidence."""
import argparse,hashlib,json,statistics
from pathlib import Path
from audit_outputs import canonical,expected
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];checks=0
def require(ok,detail):
    global checks
    checks+=1
    if not ok:raise AssertionError(detail)
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sources(directory,values,current):
    for path,digest in values.items():
        normalized=path.replace('\\','/');name=normalized.rsplit('/',1)[-1]
        require(sha(directory/'sources'/digest/name)==digest,('saved source',path))
        if current:require(sha(ROOT/normalized)==digest,('current source',path))
def lifecycle(row,spec):
    events=row['events'];states={};pids={};used=0;peak=0;live=0;peak_live=0;spawned=0;reaped=0;successful=0;failed=False;stopping=False;clock=-1
    capacity=spec['record_bytes']+spec['sqlite_bytes']
    for event in events:
        kind=event['event'];index=event.get('index')
        require(event['elapsed_ns']>=clock,('monotonic',row['name']));clock=event['elapsed_ns']
        if kind=='started':require(not states and event['worker_capacity']==capacity and event['jobs']==len(spec['jobs']),kind)
        elif kind=='admitted':
            require(not failed and not stopping and index not in states and index==len(states),('FIFO admission',row['name'],index))
            states[index]='admitted';used+=capacity
        elif kind=='spawned':
            require(states[index]=='admitted' and event['pid']>0,kind);states[index]='spawned';pids[index]=event['pid'];live+=1;spawned+=1
        elif kind=='spawn_failed':require(states[index]=='admitted',kind);states[index]='spawn_failed';failed=True
        elif kind=='reaped':
            require(states[index]=='spawned' and event['pid']==pids[index],('OS reap before credit',row['name'],index))
            require(event['cancelled']==stopping,('cancel after stop',row['name']))
            states[index]='reaped';live-=1;reaped+=1;successful+=int(event['success']);failed|=not event['success']
        elif kind=='released':
            require(states[index] in ('reaped','spawn_failed'),('release before wait',row['name'],index));states[index]='released';used-=capacity
        elif kind=='stopping':require(not stopping and event['active']==live,kind);stopping=True;failed=True
        elif kind=='kill_requested':require(stopping and states[index]=='spawned' and event['pid']==pids[index],kind)
        elif kind=='finished':
            require(used==live==0 and spawned==reaped==event['spawned']==event['reaped'],('drained',row['name']))
            require(successful==event['successful'] and event['not_started']==len(spec['jobs'])-spawned,kind)
            require(event['peak_active']==peak_live and (event['status']=='pass')==(not failed and successful==len(spec['jobs'])),kind)
        else:raise AssertionError(('unknown event',kind))
        peak=max(peak,used);peak_live=max(peak_live,live)
        require(event['budget']['used']==used and event['budget']['peak']==peak and event['budget']['limit']==spec['total_bytes'] and used<=spec['total_bytes'],('aggregate invariant',row['name'],kind))
    require(events[0]['event']=='started' and events[-1]['event']=='finished',row['name'])
    return events[-1]
def case(directory,name,commands):
    folder=directory/'cases'/name;row=load(folder/'receipt.json');spec=load(folder/'request.json') if name!='oversized' else None
    require(row['name']==name and row['validated'],name)
    for filename,key in [('request.json','request_sha256'),('stdout.txt','stdout_sha256'),('stderr.txt','stderr_sha256')]:require(sha(folder/filename)==row[key],(name,filename))
    raw=[json.loads(line) for line in (folder/'stdout.txt').read_text(encoding='utf-8').splitlines()]
    require(raw==row['events'],('raw events',name))
    starts=[c for c in commands if c['kind']=='batch_started' and c['name']==name];ends=[c for c in commands if c['kind']=='batch_finished' and c['name']==name];valid=[c for c in commands if c['kind']=='batch_validated' and c['name']==name]
    require(len(starts)==len(ends)==len(valid)==1 and valid[0]['receipt_sha256']==sha(folder/'receipt.json'),('journal case',name))
    require(starts[0]['argv']==row['argv'] and starts[0]['request_sha256']==row['request_sha256'],('start',name))
    for key in ('events','exit_code','process_wall_ns','stdout_sha256','stderr_sha256','intervention'):require(ends[0][key]==row[key],('raw finish',name,key))
    if not raw:
        require(row['exit_code']==1 and not (folder/'children').exists(),('invalid before spawn',name));return row
    final=lifecycle(row,spec);require((row['exit_code']==0)==(final['status']=='pass'),name)
    reaps={e['index']:e for e in raw if e['event']=='reaped'}
    output_audit=load(folder/'outputs-audit.json');oracle,expected_files=expected(directory)
    require(output_audit['status']=='pass' and output_audit['auditor_sha256']==sha(HERE/'audit_outputs.py'),('output auditor',name))
    audits={c['index']:c for c in output_audit['children']}
    require(len(reaps)==len(row['children']),('child count',name))
    for child in row['children']:
        index=child['index'];require(child['success']==reaps[index]['success'],('child status',name,index))
        for stream in ('stdout','stderr'):require(sha(folder/'children'/f'{index}.{stream}.txt')==child[stream+'_sha256'],('child log',name,index,stream))
        if child['success']:
            value=load(folder/'children'/f'{index}.stdout.txt');require(value==child['value'] and child['output_parity'],('child raw result',name,index))
            require(value['source_host_access_attempts']==0 and value['result']['source_reads']==0 and value['result']['materialized_files']==len(expected_files),('oracle/source',name,index))
            audit=audits[index];require(audit['files']==len(expected_files) and audit['provider_canonical_sha256']==canonical(oracle) and audit['file_path_digest_list_sha256']==canonical(expected_files) and audit['source_receipt_sha256']==sha(folder/'receipt.json'),('host reread output parity',name,index))
            memory=value['shared_memory'];require(memory['root_after_release']['used']==memory['records_after_close']['used']==memory['sqlite_after_close']==0,('child release',name,index))
            require(memory['root_before_release']['used']==memory['root_before_release']['limit']==spec['record_bytes']+spec['sqlite_bytes'],('child common',name,index))
            require(memory['records_after_close']['peak']<=memory['records_after_close']['limit']==spec['record_bytes'] and memory['sqlite_peak']<=memory['active_hard_limit']==memory['sqlite_limit']==spec['sqlite_bytes'],('child partitions',name,index))
            require(not value['result']['accounting']['allocation_probe_enabled'] and memory['restored_hard_limit']==0,('normal worker',name,index))
    return row
def stats(values):return {'n':len(values),'median':statistics.median(values),'min':min(values),'max':max(values)}
def main():
    p=argparse.ArgumentParser();p.add_argument('--require-current-source',action='store_true');p.add_argument('--checks-only',action='store_true');a=p.parse_args();hosts={}
    for host in ('windows','wsl'):
        base=HERE/'results';build_dir=base/f'{host}-build-v2';build=load(build_dir/'build.json');require(build['status']=='pass',host);sources(build_dir,build['sources'],a.require_current_source)
        for row in build['commands']:
            require(row['exit_code']==0,(host,row['name']))
            for stream in ('stdout','stderr'):require(sha(build_dir/f"{row['name']}.{stream}.txt")==row[stream+'_sha256'],('build log',host))
        require('test result: ok. 6 passed' in (build_dir/'unit.stdout.txt').read_text(encoding='utf-8'),('units',host))
        prior=load(ROOT/'research/shared-memory/results'/f'{host}-build-v2/build.json');require(build['worker']==prior['binaries']['normal'] and build['prior_build_sha256']==sha(ROOT/'research/shared-memory/results'/f'{host}-build-v2/build.json'),('qualified worker',host))
        failed_dir=base/f'{host}-check-v1';failed=load(failed_dir/'cases/cap-4/receipt.json');sources(failed_dir,load(failed_dir/'inputs.json')['sources'],False)
        require(failed['exit_code']==1 and (failed_dir/'failure.txt').exists(),('preserved integration failure',host))
        lifecycle(failed,load(failed_dir/'cases/cap-4/request.json'))
        error=(failed_dir/'cases/cap-4/children/0.stderr.txt').read_text(encoding='utf-8');require(('os error 183' if host=='windows' else 'os error 17') in error,('output ownership',host))
        checked=None;timed=None
        for phase in ('check',) if a.checks_only else ('check','benchmark'):
            directory=base/f'{host}-{phase}-v2';inputs=load(directory/'inputs.json');result=load(directory/(phase+'.json'))
            require(result['status']=='pass',host+phase);sources(directory,inputs['sources'],a.require_current_source)
            require(inputs['build_sha256']==sha(build_dir/'build.json') and inputs['worker']==build['worker'] and inputs['supervisor']==build['supervisor'],('binary provenance',host,phase))
            for file,key in [('manifest-1000.json','manifest_sha256'),('oracle-1000.json','oracle_sha256')]:require(sha(directory/file)==inputs[key],('oracle provenance',host,phase))
            original=ROOT/'research/shared-memory/results'/f'{host}-study-v2';require(inputs['prior_study_sha256']==sha(original/'study.json'),('graph provenance',host,phase))
            require(sha(directory/'manifest-1000.json')==sha(original/'manifest-1000.json') and sha(directory/'oracle-1000.json')==sha(original/'oracle-1000.json'),('oracle source',host,phase))
            commands=[json.loads(line) for line in (directory/'commands.jsonl').read_text(encoding='utf-8').splitlines()];rows={name:case(directory,name,commands) for name in result['cases']}
            if phase=='check':
                require(len(rows)==22,('correctness matrix',host))
                for cap,peak in [(4,1),(8,2),(16,4),(10,2)]:require(rows[f'cap-{cap}']['events'][-1]['peak_active']==peak and rows[f'cap-{cap}']['exit_code']==0,('cap case',host,cap))
                for name,prefix in [('spawn-failed','spawn_failed'),('child-failed','worker_failed'),('timeout','timeout'),('cancel','cancelled'),('kill','worker_failed')]:require(rows[name]['events'][-1]['failure'].startswith(prefix),('failure cause',host,name))
                require(rows['kill']['intervention']['pid']==rows['kill']['intervention']['spawn_event']['pid'] and rows['cancel']['intervention']['kind']=='cancel_file',('controlled interruption',host))
                require(result['recovery']['counts']['value']['leases']==0 and rows['recovery']['exit_code']==0,('recovery',host));checked={'cases':len(rows),'success_jobs':sum(sum(x['success'] for x in r['children']) for r in rows.values())}
            else:
                require(len(rows)==15 and len(result['rotations'])==5 and result['correctness_sha256']==sha(base/f'{host}-check-v2/check.json'),('timing gate',host));timed={}
                for cap in (4,8,16):
                    selected=[r for name,r in rows.items() if name.endswith(f'cap-{cap}')];require(len(selected)==5 and all(r['events'][-1]['successful']==4 and r['events'][-1]['peak_active']==cap//4 for r in selected),('timing matrix',host,cap))
                    timed[str(cap)]={'wall_s':stats([r['process_wall_ns']/1e9 for r in selected]),'parent_reserved_peak_mib':stats([r['events'][-1]['budget']['peak']/1024**2 for r in selected]),'sum_child_native_s':stats([sum(x['value']['native_wall_ns'] for x in r['children'])/1e9 for r in selected])}
                for rotation in result['rotations']:
                    order=[4,8,16];i=rotation['index']%3;require(rotation['order_mib']==order[i:]+order[:i],('rotation',host))
                for cap in ('8','16'):timed[cap]['median_batch_speedup_vs_4']=timed['4']['wall_s']['median']/timed[cap]['wall_s']['median']
        hosts[host]={'correctness':checked,'timing':timed}
    summary={'status':'pass','audit_checks':checks,'hosts':hosts,'scope':'finite trusted worker admission, not RSS or general scheduler','m0':'incomplete'}
    if not a.checks_only:(HERE/'results/summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
    print(json.dumps(summary))
if __name__=='__main__':main()
