"""Independent generation/parent-death audit, reusing prior lifecycle replay."""
import argparse,importlib.util,json,statistics,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/workers'))
spec=importlib.util.spec_from_file_location('worker_audit',ROOT/'research/workers/verify.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
load=v.load;sha=v.sha;require=v.require
def case(directory,name,commands):
    folder=directory/'cases'/name
    if name not in ('live-coordinator','corrupt-generation'):row=v.case(directory,name,commands)
    else:
        row=load(folder/'receipt.json');require(row['validated'] and row['exit_code']==1 and not row['events'],name)
        for file,key in [('request.json','request_sha256'),('stdout.txt','stdout_sha256'),('stderr.txt','stderr_sha256')]:require(sha(folder/file)==row[key],(name,file))
        require(not list((folder/'children').glob('*')),('no child',name))
        message='coordinator already active' if name=='live-coordinator' else 'invalid generation metadata';require(message in (folder/'stderr.txt').read_text(encoding='utf-8'),name)
        require(any(c['kind']=='batch_validated' and c['name']==name and c['receipt_sha256']==sha(folder/'receipt.json') for c in commands),('invalid receipt',name))
    if row['events']:
        protected='--recover-state' in row['argv'];recovery=row['events'][0]['recovery']
        require(bool(recovery)==protected,('mode',name))
        if protected:
            require(recovery['generation']>0 and recovery['mechanism'] in ('linux-pdeathsig-sigkill-parent-recheck','windows-inherited-private-kill-on-close-job'),('protection',name))
            for child in row['children']:
                if child['success']:require(child['value']['generation']==recovery['generation'],('child generation',name))
    return row
def faults(directory,result,commands,rows):
    measurements=[];counts=[];previous_generation=0
    require(len(result['faults'])==8,'fault matrix')
    for name in result['faults']:
        folder=directory/'faults'/name;row=load(folder/'receipt.json');kill=load(folder/'kill-receipt.json')
        require(row['status']=='pass' and row['parent_exit']!=0 and all(row[k]==value for k,value in kill.items()),('kill/replay receipts',name))
        for file,key in [('request.json','request_sha256'),('stdout.txt','stdout_sha256'),('stderr.txt','stderr_sha256')]:require(sha(folder/file)==row[key],('fault raw',name,file))
        for path,digest in row['child_logs'].items():require(sha(folder/path)==digest,('child log',name,path))
        require([json.loads(x) for x in (folder/'stdout.txt').read_text(encoding='utf-8').splitlines()]==row['events'],('fault events',name))
        require(not any(e['event']=='finished' for e in row['events']),('no false cleanup',name))
        require(any(c['kind']=='crash_verified' and c['name']==name and c['receipt_sha256']==sha(folder/'kill-receipt.json') for c in commands),('kill witness',name))
        require(any(c['kind']=='crash_replayed' and c['name']==name and c['receipt_sha256']==sha(folder/'receipt.json') for c in commands),('replay witness',name))
        identities={p['pid']:p for p in row['observed_children']};require(all(p['parent_pid']==row['parent']['pid'] and p['create_time']>=row['parent']['create_time'] for p in identities.values()),('owned process',name))
        if row['control']:
            require(name=='unprotected-control' and row['cleanup_used'] and row['live_orphans'] and '--recover-state' not in row['argv'],'positive control')
        else:
            require(not row['cleanup_used'] and '--recover-state' in row['argv'],('OS-only containment',name))
            require(all(p['state'] in ('gone','zombie','dead') for p in row['child_final_states']) and {p['pid'] for p in row['child_final_states']}==set(identities),('no live child',name))
            expected=0 if name=='parent-before-spawn' else 1 if name=='parent-after-spawn' else 2
            require(len(identities)==expected,('observed window',name));counts.append(expected);measurements.append(row['stop_observation_ns']/1e6)
            if row['point']:
                require(row['environment_override']['PBE_LIFETIME_PAUSE']==row['point'] and all(m['point']==row['point'] for m in row['markers']),('probe window',name))
                if name.startswith('worker-'):require({m['pid'] for m in row['markers']}==set(identities),('worker marker identity',name))
            generation=row['events'][0]['recovery']['generation'];require(generation>previous_generation,('generation before crash',name));previous_generation=generation
        replay=rows[row['recovery']['case']];require(replay['exit_code']==0 and row['recovery']['counts']['value']['leases']==0,('GC replay',name))
        generation=replay['events'][0]['recovery']['generation'];require(generation>previous_generation,('fresh replay generation',name));previous_generation=generation
    return {'protected_kills':7,'protected_children':sum(counts),'stop_observation_ms':v.stats(measurements),'last_replay_generation':previous_generation}
def main():
    p=argparse.ArgumentParser();p.add_argument('--require-current-source',action='store_true');p.add_argument('--checks-only',action='store_true');a=p.parse_args();hosts={}
    for host in ('windows','wsl'):
        base=HERE/'results';build_dir=base/f'{host}-build-v2';build=load(build_dir/'build.json');require(build['status']=='pass',host);v.sources(build_dir,build['sources'],a.require_current_source)
        for command in build['commands']:
            require(command['exit_code']==0,(host,command['name']))
            for stream in ('stdout','stderr'):require(sha(build_dir/f"{command['name']}.{stream}.txt")==command[stream+'_sha256'],('build raw',host))
        for name,count in [('supervisor',7),('worker',14)]:require(f'test result: ok. {count} passed' in (build_dir/f'{name}-unit.stdout.txt').read_text(encoding='utf-8'),('units',host,name))
        host_result={}
        for phase in ('check',) if a.checks_only else ('check','benchmark'):
            directory=base/f'{host}-{phase}-v1';inputs=load(directory/'inputs.json');result=load(directory/(phase+'.json'));require(result['status']=='pass',(host,phase))
            v.sources(directory,inputs['source_sha256'] if 'source_sha256' in inputs else inputs['sources'],a.require_current_source)
            require(inputs['recovery_build_sha256']==sha(build_dir/'build.json') and inputs['supervisor']==build['normal']['supervisor'] and inputs['worker']==build['normal']['worker'],('normal binary provenance',host,phase))
            adapter=directory.with_name(directory.name+'-adapter.json');require(inputs['build_sha256']==sha(adapter) and load(adapter)['original_build_sha256']==sha(build_dir/'build.json'),('adapter',host,phase))
            prior=ROOT/'research/shared-memory/results'/f'{host}-study-v2';require(inputs['prior_study_sha256']==sha(prior/'study.json'),('prior graph',host))
            for name,key in [('manifest-1000.json','manifest_sha256'),('oracle-1000.json','oracle_sha256')]:require(sha(directory/name)==inputs[key]==sha(prior/name),('oracle',host,name))
            commands=[json.loads(line) for line in (directory/'commands.jsonl').read_text(encoding='utf-8').splitlines()];rows={name:case(directory,name,commands) for name in result['cases']}
            if phase=='check':
                require(len(rows)==33,('correctness matrix',host));host_result['correctness']={'batches':len(rows),'successful_workers':sum(sum(c['success'] for c in r['children']) for r in rows.values()),**faults(directory,result,commands,rows)}
                fence=rows['generation-fence'];require(fence['intervention']['kind']=='generation_fence_released' and fence['intervention']['blocked_seconds']>=.2 and fence['events'][0]['recovery']['generation']==fence['intervention']['old_generation']+1,('restart fence',host))
                require(any(c['kind']=='generation_fence_observed' and c['old_generation']==fence['intervention']['old_generation'] for c in commands),('fence witness',host))
                require(len(result['generation_invalid'])==3,('worker invalid flags',host))
                for invalid in result['generation_invalid']:require(invalid['receipt']['exit_code']==1 and not invalid['receipt']['stdout'],('reject before admission',host,invalid['name']))
                old=ROOT/'research/workers/results'/f'{host}-build-v2/build.json';require(inputs['old_build_sha256']==sha(old),('old control provenance',host))
                for name in result['faults']:
                    fault=load(directory/'faults'/name/'receipt.json');pair=inputs['old_binaries'] if fault['control'] else build['probe' if fault['point'] else 'normal'];require(fault['binaries']==pair,('fault build',host,name))
            else:
                require(len(rows)==10 and len(result['pairs'])==5 and result['correctness_sha256']==sha(base/f'{host}-check-v1/check.json'),('timing gate',host));timing={};ratios=[]
                for mode in ('legacy','protected'):
                    values=[r['process_wall_ns']/1e9 for name,r in rows.items() if name.endswith(mode)];require(len(values)==5,('timing n',mode));timing[mode]=v.stats(values)
                for pair in result['pairs']:
                    require(pair['order']==(['legacy','protected'] if pair['index']%2==0 else ['protected','legacy']),('pair order',host))
                    left=rows[pair['cases']['legacy']];right=rows[pair['cases']['protected']];ratios.append(right['process_wall_ns']/left['process_wall_ns'])
                    require(all(r['events'][-1]['successful']==4 and r['events'][-1]['budget']['peak']==8*1024**2 for r in (left,right)),('matched work/cap',host))
                timing['paired_ratio']=v.stats(ratios);host_result['timing']=timing
        hosts[host]=host_result
    failed=HERE/'results/wsl-build-v1/worker-unit.stderr.txt';require('compiler unexpectedly panicked' in failed.read_text(encoding='utf-8'),'retained compiler ICE')
    summary={'status':'pass','audit_checks':v.checks,'hosts':hosts,'scope':'trusted leaf parent-death containment and generation-fenced full replay','m0':'incomplete'}
    if not a.checks_only:(HERE/'results/summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
    print(json.dumps(summary))
if __name__=='__main__':main()
