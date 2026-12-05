"""Independent raw-receipt audit, component accounting and observer comparison."""
import argparse,hashlib,json,math,re,statistics
from pathlib import Path
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):return json.loads(path.read_text(encoding='utf-8'))
def q(values):
    values=sorted(values);return {'n':len(values),'p50':statistics.median(values),'p95':values[math.ceil(.95*len(values))-1],'p99':values[math.ceil(.99*len(values))-1],'min':values[0],'max':values[-1]}
checks=0
def require(value):
    global checks
    assert value;checks+=1
def audit(folder):
    d=load(folder/'result.json');require(d['status']=='pass');require(len(d['rows'])==30 and len(d['misses'])==6)
    build=load(folder/'build/build.json');require(sha(folder/'build/build.json')==d['build_sha256'])
    require(build['status']=='pass' and build['binary']['sha256']==d['binaries']['probe'])
    require(sha(folder/'original-build.json')==d['original_build_sha256'])
    require(load(folder/'original-build.json')['normal']['worker']['sha256']==d['binaries']['original'])
    for location,digest in build['sources'].items():require(sha(folder/'build/sources'/digest/Path(location).name)==digest)
    for location,digest in d['sources'].items():require(sha(folder/'sources'/digest/Path(location).name)==digest)
    commands=[json.loads(line) for line in (folder/'native/commands.jsonl').read_text(encoding='utf-8').splitlines()]
    starts={x['id']:x for x in commands if x['kind']=='start'};finished={x['id']:x for x in commands if x['kind']=='finish'}
    require(starts.keys()==finished.keys() and len(finished)==36)
    for row in d['rows']+d['misses']:
        raw=finished[row['id']];require(starts[row['id']]['argv']==raw['argv'])
        require(all(raw[k]==v for k,v in row.items() if k not in ('shape','block','arm','value')))
    stats=[];overheads=[];components=[]
    for shape in ('small','large'):
        fixture=load(folder/(shape+'-fixture.json'));f=d['fixtures'][shape]
        require(sha(folder/(shape+'-fixture.json'))==f['fixture_sha256'])
        require(f['depth']==(1000 if shape=='small' else 1000000))
        require(f['root']==fixture['roots'][str(f['depth'])]['id'])
        require(f['postcheck']=='leases empty; foreign_key_check passed')
        for arm in ('original','control','probe'):
            rows=[r for r in d['rows'] if r['shape']==shape and r['arm']==arm];require([r['block'] for r in rows]==list(range(5)))
            samples=[];blocks=[]
            for row in rows:
                v=json.loads(finished[row['id']]['stdout']);require(v==row['value'])
                require(v['result']['root']==f['root'] and v['record_reads']==100 and len(v['samples'])==100)
                require(v['sqlite_memory']['after_close']['current_bytes']==0)
                if arm=='original':require(v['source_host_access_attempts']==0)
                for s in v['samples']:
                    require(s['lookup']['sql_access']=={'denied':0,'reads':{'bindings':4,'records':5},'writes':{'leases':1}})
                    if arm=='probe':
                        for field,names,total in [('acquire_stages',{'begin','binding','file_create','file_lock','file_write','file_sync','lease_insert','record_get','commit'},s['lookup']['lookup_ns']),('release_stages',{'begin','lease_delete','commit','file_unlock','file_close','file_unlink'},s['release_ns'])]:
                            require(set(s[field])==names);require(all(x[0]==1 for x in s[field].values()))
                            require(sum(x[1] for x in s[field].values())<=total)
                    elif arm=='control':require(s['acquire_stages']=={} and s['release_stages']=={})
                samples+=v['samples']
                blocks.append({'block':row['block'],'acquire_ms':q([s['lookup']['lookup_ns']/1e6 for s in v['samples']]),
                    'cycle_ms':q([(s['lookup']['lookup_ns']+s['release_ns'])/1e6 for s in v['samples']])})
            stats.append({'shape':shape,'arm':arm,'acquire_ms':q([s['lookup']['lookup_ns']/1e6 for s in samples]),
                'release_ms':q([s['release_ns']/1e6 for s in samples]),'blocks':blocks,
                'process_cpu_ms':q([r['os_process_cpu_ns']/1e6 for r in rows]),
                'process_peak_rss_bytes':q([r['os_peak_rss_bytes_at_completion'] for r in rows])})
            if arm=='probe':
                acq_total=sum(s['lookup']['lookup_ns'] for s in samples);rel_total=sum(s['release_ns'] for s in samples)
                for field,total in [('acquire_stages',acq_total),('release_stages',rel_total)]:
                    for name in samples[0][field]:
                        times=[s[field][name][1] for s in samples]
                        components.append({'shape':shape,'operation':field,'stage':name,'ms':q([x/1e6 for x in times]),'share_of_total':sum(times)/total})
        for numerator,denominator,name in [('probe','control','timer'),('control','original','wrapper')]:
            rows={x['arm']:x for x in stats if x['shape']==shape}
            ratios=[rows[numerator]['blocks'][i]['cycle_ms']['p50']/rows[denominator]['blocks'][i]['cycle_ms']['p50']-1 for i in range(5)]
            overheads.append({'shape':shape,'kind':name,'paired_cycle_median_fraction':q(ratios)})
        for row in [r for r in d['misses'] if r['shape']==shape]:
            require(row['exit_code']==1 and 'exact miss' in row['stderr'] and not row['stdout'])
        actual_order=[r['arm'] for r in d['rows'] if r['shape']==shape]
        arms=['original','control','probe'];require(actual_order==sum([arms[i%3:]+arms[:i%3] for i in range(5)],[]))
    return {'host':d['host'],'status':'pass','result_sha256':sha(folder/'result.json'),'commands_sha256':sha(folder/'native/commands.jsonl'),'stats':stats,'components':components,'overheads':overheads}
def trace(folder):
    d=load(folder/'result.json');require(d['status']=='pass');require(sha(folder/'syscalls.txt')==d['syscalls_sha256'])
    require(sha(folder/'fixture.json')==d['fixture_receipt_sha256']);require(sha(folder/'build.json')==d['build_receipt_sha256'])
    require(load(folder/'build.json')['normal']['worker']['sha256']==d['binary_sha256'])
    for location,digest in d['sources'].items():require(sha(folder/'sources'/digest/Path(location).name)==digest)
    timing={}
    for row in d['commands']:
        name=row['name']
        for stream in ('stdout','stderr'):require(sha(folder/(name+'.'+stream+'.txt'))==row[stream+'_sha256'])
        v=load(folder/(name+'.stdout.txt'));require(row['exit_code']==0 and v['record_reads']==100 and v['result']['root']==d['root'])
        require(v['source_host_access_attempts']==0)
        timing[name]={'native_ms':v['native_wall_ns']/1e6,'lookup_ms':q([s['lookup']['lookup_ns']/1e6 for s in v['samples']])}
    groups={};pattern=re.compile(r'\b(fsync|fdatasync)\(\d+<([^>]+)>\)\s+=\s+0\s+<([0-9.]+)>$')
    for line in (folder/'syscalls.txt').read_text(encoding='utf-8').splitlines():
        m=pattern.search(line)
        if not m:continue
        path=m[2];kind='lease_file' if '/graph.leases/' in path else 'wal' if path.endswith('graph.db-wal') else 'db' if path.endswith('graph.db') else 'directory_or_other'
        groups.setdefault(kind,[]).append(float(m[3])*1000)
    require(len(groups['lease_file'])==100);require(len(groups['wal'])>=200)
    return {'folder':folder.name,'depth':d['depth'],'syscalls_sha256':d['syscalls_sha256'],'timing':timing,
        'sync_calls':{k:{'count':len(v),'sum_ms':sum(v),'duration_ms':q(v)} for k,v in groups.items()},
        'scope':'traced full process including open/close; syscall durations are observer-affected'}
p=argparse.ArgumentParser();p.add_argument('--matrix',action='append',required=True);p.add_argument('--trace',action='append',required=True);p.add_argument('--output',required=True);a=p.parse_args()
out=Path(a.output);require(not out.exists())
result={'matrices':[audit(Path(x)) for x in a.matrix],'traces':[trace(Path(x)) for x in a.trace]}
result.update(status='pass',audit_checks=checks,scope='diagnostic attribution; no durability change or P04/G2 promotion')
out.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in result.items() if k not in ('matrices','traces')}))
