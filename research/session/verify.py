"""Offline raw-receipt audit and paired statistics; no benchmark rerun."""
import argparse,hashlib,json,math,statistics
from pathlib import Path
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
checks=0
def require(v):
    global checks
    assert v;checks+=1
def q(v):
    if not v:return None
    v=sorted(v);return {'n':len(v),'p50':statistics.median(v),'p95':v[math.ceil(.95*len(v))-1],'min':v[0],'max':v[-1]}
def sources(folder,values):
    for location,h in values.items():require(sha(folder/'sources'/h/Path(location).name)==h)
def build_audit(folder,d):
    build=load(folder/'build/build.json');require(build['status']=='pass');require(sha(folder/'build/build.json')==d['build_sha256']);require(build['binary']==d['binary']);sources(folder/'build',build['sources'])
    for c in build['commands']:
        require(c['exit_code']==0)
        for stream in ('stdout','stderr'):require(sha(folder/'build'/(c['name']+'.'+stream+'.txt'))==c[stream+'_sha256'])
    sources(folder,d['sources'])
def raw(folder):
    rows=[json.loads(line) for line in (folder/'native/commands.jsonl').read_text(encoding='utf-8').splitlines()]
    starts={r['id']:r for r in rows if r['kind']=='start'};ends={r['id']:r for r in rows if r['kind']=='finish'}
    require(starts.keys()==ends.keys())
    for id,r in ends.items():require(starts[id]['argv']==r['argv'])
    return rows,ends
def correct(folder):
    d=load(folder/'result.json');require(d['status']=='pass');build_audit(folder,d);rows,ends=raw(folder)
    expected={'ordinary_close','ordinary_drop','request_cap','invalid_limit','maximum_limit','missing_context','admission_revoke','admission_unbind','rebound_root','corrupt_record','admitted_unbind_gc','cancel_after_admission','kill_committed_owner','kill_before_commit','two_owners','concurrent_gc_reads'}
    require({c['name'] for c in d['cases']}==expected and len(d['cases'])==16);require(all(c['status']=='pass' for c in d['cases']))
    starts={r['id']:r for r in rows if r['kind']=='session_start'};stops={r['id']:r for r in rows if r['kind']=='session_finish'};require(starts.keys()==stops.keys())
    for id,r in stops.items():require(r['exit_code']!=0 if r['killed'] else r['exit_code']==0)
    for r in rows:
        if r['kind']=='session_stdout':
            v=json.loads(r['raw']);require(v==r['value'])
            if v['event']=='read':require(v['lookup']['sql_access']=={'reads':{'bindings':4,'records':4},'writes':{},'denied':0})
    barrier=next(id for id,r in starts.items() if 'admitted_unbind_gc' in ' '.join(r['argv']))
    events=[r['value']['event'] for r in rows if r['kind']=='session_stdout' and r['id']==barrier]
    require(events==['held','admitted','read','rejected'])
    two=[id for id,r in starts.items() if 'two_owners' in ' '.join(r['argv'])];require(len(two)==2 and sum(stops[id]['killed'] for id in two)==1)
    require(sum(r['kind']=='gc_overlap_start' for r in rows)==3);require(sum(r['kind']=='gc_overlap_finish' and r['exit_code']==0 for r in rows)==3)
    return {'host':d['host'],'status':'pass','cases':len(d['cases']),'runtime_assertions':d['checks'],'result_sha256':sha(folder/'result.json'),'commands_sha256':sha(folder/'native/commands.jsonl')}
def matrix(folder):
    d=load(folder/'result.json');require(d['status']=='pass' and len(d['rows'])==80);build_audit(folder,d)
    require(sha(folder/'correctness.json')==d['correctness_sha256']);require(load(folder/'correctness.json')['status']=='pass')
    require(load(folder/'correctness.json')['binary']==d['binary'])
    _,ends=raw(folder);require(len(ends)==80);stats=[];pairs=[]
    for shape in ('small','large'):
        f=d['fixtures'][shape];fixture=load(folder/(shape+'-fixture.json'))
        require(sha(folder/(shape+'-fixture.json'))==f['fixture_sha256']);require(f['root']==fixture['roots'][str(f['depth'])]['id']);require(f['postcheck']=='leases empty; foreign_key_check passed')
        for count in (1,10,100,1000):
            allrows=[r for r in d['rows'] if r['shape']==shape and r['count']==count]
            require([(r['block'],r['mode']) for r in allrows]==[(b,m) for b in range(5) for m in (['baseline','session'] if b%2==0 else ['session','baseline'])])
            digest=None
            for mode in ('baseline','session'):
                subset=[r for r in allrows if r['mode']==mode];values=[]
                for r in subset:
                    native=ends[r['id']];require(all(native[k]==v for k,v in r.items() if k not in ('shape','count','block','mode','value')))
                    wrapper=json.loads(native['stdout']);require(wrapper==r['value']);v=wrapper['value'];values.append(v)
                    require(native['exit_code']==0 and not native['stderr']);require(v['root']==f['root'] and v['record_reads']==count and v['count']==count and v['mode']==mode)
                    require(len(v['samples'])==count and len(v['release_ns'])==(count if mode=='baseline' else 1));require(wrapper['sqlite_memory']['after_close']['current_bytes']==0)
                    if digest is None:digest=v['data_sha256']
                    require(v['data_sha256']==digest)
                    for i,s in enumerate(v['samples']):
                        access={'reads':{'bindings':4,'records':5},'writes':{'leases':1},'denied':0} if mode=='baseline' or i==0 else {'reads':{'bindings':4,'records':4},'writes':{},'denied':0}
                        require(s['lookup']['sql_access']==access);require(s['lookup']['integrity_ns']<=s['lookup']['lookup_ns']<=s['response_ns'])
                    require(sum(s['response_ns'] for s in v['samples'])+sum(v['release_ns'])<=v['batch_ns'])
                stats.append({'shape':shape,'count':count,'mode':mode,
                    'first_response_ms':q([v['samples'][0]['response_ns']/1e6 for v in values]),
                    'subsequent_response_us':q([s['response_ns']/1e3 for v in values for s in v['samples'][1:]]),
                    'batch_ms':q([v['batch_ns']/1e6 for v in values]),'amortized_us':q([v['batch_ns']/count/1e3 for v in values]),
                    'release_total_ms':q([sum(v['release_ns'])/1e6 for v in values]),
                    'open_ms':q([r['value']['open_ns']/1e6 for r in subset]),'close_ms':q([r['value']['close_ns']/1e6 for r in subset]),
                    'native_ms':q([r['value']['native_ns']/1e6 for r in subset]),
                    'os_rss_mib':q([r['os_peak_rss_bytes_at_completion']/2**20 for r in subset]),'os_cpu_ms':q([r['os_process_cpu_ns']/1e6 for r in subset]),
                    'os_completion_ms':q([r['observable_completion_ns']/1e6 for r in subset])})
            ratios=[]
            for b in range(5):
                v={r['mode']:r['value']['value'] for r in allrows if r['block']==b};ratios.append(v['baseline']['batch_ns']/v['session']['batch_ns'])
            pairs.append({'shape':shape,'count':count,'paired_batch_speedup':q(ratios)})
    return {'host':d['host'],'status':'pass','responses':sum(r['count'] for r in d['rows']),'result_sha256':sha(folder/'result.json'),'commands_sha256':sha(folder/'native/commands.jsonl'),'stats':stats,'pairs':pairs}
p=argparse.ArgumentParser();p.add_argument('--matrix',action='append',required=True);p.add_argument('--correctness',action='append',required=True);p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output);require(not out.exists())
result={'correctness':[correct(Path(x)) for x in a.correctness],'matrices':[matrix(Path(x)) for x in a.matrix]};result.update(status='pass',audit_checks=checks,verifier_sha256=sha(Path(__file__)),scope='bounded one-root session; standalone P04/G2/M0 remain open')
out.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in result.items() if k not in ('correctness','matrices')}))
