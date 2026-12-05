"""Independent offline audit of distinct-root correctness and measured lifecycle."""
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
def identity(kind,data,refs):
    k=kind.encode();return hashlib.sha256(b'PBE/native-slice/record/v1\0'+len(k).to_bytes(8,'little')+k+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little')+''.join(refs).encode()).hexdigest()
def expected_root(i,child):return identity('target',json.dumps({'context':'group-context','label':f'//:g{i:04}','child':child,'version':0},sort_keys=True,separators=(',',':')).encode(),[child])
def sources(folder,values):
    for location,h in values.items():require(sha(folder/'sources'/h/Path(location).name)==h)
def build_audit(folder,d):
    build=load(folder/'build/build.json');require(build['status']=='pass' and build['binary']==d['binary']);require(sha(folder/'build/build.json')==d['build_sha256']);sources(folder/'build',build['sources']);sources(folder,d['sources'])
    for c in build['commands']:
        require(c['exit_code']==0)
        for stream in ('stdout','stderr'):require(sha(folder/'build'/(c['name']+'.'+stream+'.txt'))==c[stream+'_sha256'])
def raw(folder):
    rows=[json.loads(line) for line in (folder/'native/commands.jsonl').read_text(encoding='utf-8').splitlines()]
    starts={r['id']:r for r in rows if r['kind']=='start'};ends={r['id']:r for r in rows if r['kind']=='finish'};require(starts.keys()==ends.keys())
    for id,r in ends.items():require(starts[id]['argv']==r['argv'])
    return rows,ends
def correctness(folder):
    d=load(folder/'result.json');require(d['status']=='pass');build_audit(folder,d);rows,ends=raw(folder)
    expected={'ordinary_close','ordinary_drop','empty_group','oversized_group','duplicate_labels','key_budget','context_budget','invalid_index','read_budget','maximum_group','missing_member','revoked_member','active_revocation','active_rebind','corrupt_member','admitted_unbind_gc','cancel_admitted','shared_close','shared_death','retained_by_binding','retained_by_edge','after_group_record','after_lockfile','after_group_lease','after_group_commit','after_group_release','during_group_reclaim'}
    require(len(d['cases'])==27 and {c['name'] for c in d['cases']}==expected);require(all(c['status']=='pass' for c in d['cases']))
    starts={r['id']:r for r in rows if r['kind']=='session_start'};stops={r['id']:r for r in rows if r['kind']=='session_finish'};require(starts.keys()==stops.keys())
    for id,r in stops.items():require(r['exit_code']!=0 if r['killed'] else r['exit_code']==0)
    for r in rows:
        if r['kind']=='session_stdout':
            v=json.loads(r['raw']);require(v==r['value'])
            if v['event']=='held':require(v['pin']['group_id']==identity('pin-group',b'group-v1',v['roots']))
            if v['event']=='read':require(v['lookup']['sql_access']=={'reads':{'bindings':4,'records':4},'writes':{},'denied':0})
    final_counts={};seed_count=0
    for r in ends.values():
        if r['exit_code']!=0:continue
        v=json.loads(r['stdout'])['value'];cmd=r['argv'][1];db=r['argv'][r['argv'].index('--db')+1]
        if cmd=='counts':final_counts[db]=v
        if cmd=='seed':
            seed_count+=1;require(v['roots']==[expected_root(i,identity('blob',f'group-child-{i}'.encode(),[])) for i in range(v['count'])])
    require(seed_count==27 and len(final_counts)==27);require(all(all(n==0 for n in v.values()) for v in final_counts.values()))
    details={c['name']:c['detail'] for c in d['cases'] if c['detail']}
    require(details['admitted_unbind_gc']['while_pinned']=={'records':7,'edges':6,'bindings':0,'leases':1})
    require(details['admitted_unbind_gc']['after_close_before_full_gc']=={'records':6,'edges':3,'bindings':0,'leases':0})
    require(details['shared_death']['surviving_owner']=={'records':7,'edges':6,'bindings':0,'leases':1})
    barrier=next(id for id,r in starts.items() if 'admitted_unbind_gc' in ' '.join(r['argv']))
    require([r['value']['event'] for r in rows if r['kind']=='session_stdout' and r['id']==barrier]==['held','admitted','read','rejected'])
    return {'host':d['host'],'status':'pass','cases':27,'runtime_assertions':d['checks'],'retention':details,'result_sha256':sha(folder/'result.json'),'commands_sha256':sha(folder/'native/commands.jsonl')}
def matrix(folder):
    d=load(folder/'result.json');require(d['status']=='pass' and len(d['rows'])==80);build_audit(folder,d)
    proof=load(folder/'correctness.json');require(sha(folder/'correctness.json')==d['correctness_sha256']);require(proof['status']=='pass' and proof['binary']==d['binary'])
    rawrows,ends=raw(folder);require(len(ends)==82);pre=[r for r in rawrows if r['kind']=='group_absent_before'];require(len(pre)==80);stats=[];pairs=[];roots_by_shape={}
    for shape in ('small','large'):
        f=d['fixtures'][shape];fixture=load(folder/(shape+'-fixture.json'));require(sha(folder/(shape+'-fixture.json'))==f['fixture_sha256']);require(f['shared_child']==fixture['roots'][str(f['shared_child_depth'])]['id'])
        roots=[expected_root(i,f['shared_child']) for i in range(1024)];require(f['roots']==roots and len(set(roots))==1024);roots_by_shape[shape]=roots
        seed=ends[f['seed']['id']];require(json.loads(seed['stdout'])==f['seed']['value']);require(f['seed']['value']['value']['roots']==roots);require(f['postcheck']=='leases empty; foreign_key_check passed')
        for count in (1,10,100,1000):
            group_id=identity('pin-group',b'group-v1',roots[:count]);allrows=[r for r in d['rows'] if r['shape']==shape and r['count']==count]
            require([(r['block'],r['mode']) for r in allrows]==[(b,m) for b in range(5) for m in (['baseline','group'] if b%2==0 else ['group','baseline'])])
            for mode in ('baseline','group'):
                subset=[r for r in allrows if r['mode']==mode];values=[]
                for r in subset:
                    native=ends[r['id']];require(all(native[k]==v for k,v in r.items() if k not in ('shape','count','block','mode','value')))
                    wrapper=json.loads(native['stdout']);require(wrapper==r['value']);v=wrapper['value'];values.append(v)
                    require(native['exit_code']==0 and not native['stderr']);require(v['roots']==roots[:count] and v['record_reads']==count and v['count']==count and v['mode']==mode and v['group_id']==group_id and v['group_absent_after'])
                    require(sum(x['shape']==shape and x['count']==count and x['block']==r['block'] and x['mode']==mode and x['group_id']==group_id for x in pre)==1)
                    require(len(v['samples'])==count and len(v['release_ns'])==(count if mode=='baseline' else 1));require(wrapper['sqlite_memory']['after_close']['current_bytes']==0)
                    for s in v['samples']:
                        access={'reads':{'bindings':4,'records':5},'writes':{'leases':1},'denied':0} if mode=='baseline' else {'reads':{'bindings':4,'records':4},'writes':{},'denied':0}
                        require(s['lookup']['sql_access']==access);require(s['lookup']['integrity_ns']<=s['lookup']['lookup_ns']<=s['read_api_ns']<=s['response_ns'])
                    extra=0
                    if mode=='group':
                        require(v['pin']['sql_access']=={'reads':{'bindings':4*count,'records':2*count+5},'writes':{'records':1,'edges':count,'leases':1},'denied':0})
                        require(v['pin']['members']==count and v['pin']['group_id']==group_id and v['pin']['retained_key_bytes']==13+72*count)
                        require(v['pin']['pin_ns']<=v['samples'][0]['response_ns'] and v['close']['reclaimed']);require(v['close']['release_ns']==v['release_ns'][0]);extra=v['close']['reclaim_ns']
                    else:require(v['pin'] is None and v['close'] is None)
                    require(sum(s['response_ns'] for s in v['samples'])+sum(v['release_ns'])+extra<=v['batch_ns'])
                stats.append({'shape':shape,'count':count,'mode':mode,
                    'first_result_ms':q([v['samples'][0]['response_ns']/1e6 for v in values]),'member_read_us':q([s['read_api_ns']/1e3 for v in values for s in v['samples']]),
                    'batch_ms':q([v['batch_ns']/1e6 for v in values]),'amortized_us':q([v['batch_ns']/count/1e3 for v in values]),
                    'pin_ms':q([v['pin']['pin_ns']/1e6 for v in values]) if mode=='group' else None,
                    'reclaim_ms':q([v['close']['reclaim_ns']/1e6 for v in values]) if mode=='group' else None,
                    'release_total_ms':q([sum(v['release_ns'])/1e6 for v in values]),'open_ms':q([r['value']['open_ns']/1e6 for r in subset]),
                    'close_ms':q([r['value']['close_ns']/1e6 for r in subset]),'native_ms':q([r['value']['native_ns']/1e6 for r in subset]),
                    'os_rss_mib':q([r['os_peak_rss_bytes_at_completion']/2**20 for r in subset]),'os_cpu_ms':q([r['os_process_cpu_ns']/1e6 for r in subset]),'os_completion_ms':q([r['observable_completion_ns']/1e6 for r in subset])})
            batch=[];first=[]
            for b in range(5):
                v={r['mode']:r['value']['value'] for r in allrows if r['block']==b};batch.append(v['baseline']['batch_ns']/v['group']['batch_ns']);first.append(v['group']['samples'][0]['response_ns']/v['baseline']['samples'][0]['response_ns'])
            pairs.append({'shape':shape,'count':count,'batch_speedup':q(batch),'first_result_slowdown':q(first)})
    return {'host':d['host'],'status':'pass','responses':sum(r['count'] for r in d['rows']),'result_sha256':sha(folder/'result.json'),'commands_sha256':sha(folder/'native/commands.jsonl'),'root_manifest_sha256':hashlib.sha256(json.dumps(roots_by_shape,sort_keys=True).encode()).hexdigest(),'stats':stats,'pairs':pairs}
p=argparse.ArgumentParser();p.add_argument('--matrix',action='append',required=True);p.add_argument('--correctness',action='append',required=True);p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output);require(not out.exists())
result={'correctness':[correctness(Path(x)) for x in a.correctness],'matrices':[matrix(Path(x)) for x in a.matrix]};require(len({m['root_manifest_sha256'] for m in result['matrices']})==1)
result.update(status='pass',audit_checks=checks,verifier_sha256=sha(Path(__file__)),scope='bounded distinct-root batch; standalone P04/G2/M0 remain open')
out.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in result.items() if k not in ('correctness','matrices')}))
