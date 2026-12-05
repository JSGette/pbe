"""Independent archive-to-native-receipt validation and deterministic summaries."""
import datetime,gzip,hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0
def check(condition,message):
    global checks
    assert condition,message;checks+=1
def sha(b):return hashlib.sha256(b).hexdigest()
def med(values):return statistics.median(values)
def p95(values):return sorted(values)[math.ceil(len(values)*.95)-1]
def v(row):return row['value']['result']
def rate(row):return v(row)['operations']*1e9/v(row)['wall_ns']
def rss(row):return row['os_peak_rss_bytes_at_completion']/(1<<20)
summary={'scope':'Windows/WSL native P03-P05 diagnostic campaign; acceptance status is separate from successful workload completion','hosts':{}}
timed_intervals=[]
clock_backsteps=[];campaign_bounds={}
TIMED={'scale-v2','p03-tune-v6','p04-scale-v4','p05-scale-v4-recheck','p05-cancel-v5','p05-epoch-scale-v7','p05-fairness-scale-v8','p05-async-scale-v9'}
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-final-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive'];check(sha(archive.read_bytes())==manifest['archive_sha256'],'archive digest')
    original=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());check(sha((HERE/'evidence'/original['archive']).read_bytes())==original['archive_sha256'],'initial archive unchanged')
    for name,value in original['files'].items():check(manifest['files'][name]==value,'initial evidence bytes unchanged '+name)
    with zipfile.ZipFile(archive)as z:
        check(set(z.namelist())==set(manifest['files']),'archive membership')
        for name,expected in manifest['files'].items():
            data=z.read(name);check(len(data)==expected['bytes'] and sha(data)==expected['sha256'],name)
        load=lambda name:json.loads(z.read(name))
        starts={};finishes={};io={};campaigns={}
        for name in z.namelist():
            if not name.endswith('/commands.jsonl'):continue
            active=set();previous_utc=None;campaign=name.split('/')[0]
            for line in z.read(name).splitlines():
                row=json.loads(line);kind=row.get('kind');id_=row.get('id')
                if campaign in TIMED|{'p05-scale-v4'}:
                    stamp=datetime.datetime.fromisoformat(row['utc'])
                    if previous_utc and stamp<previous_utc:clock_backsteps.append({'host':host,'campaign':campaign,'backstep_ms':(previous_utc-stamp).total_seconds()*1000,'row_kind':kind,'id':id_})
                    previous_utc=stamp
                    if kind=='start':check(not active,'serial native launch order');active.add(id_)
                    elif kind=='finish':check(active=={id_},'finish before next launch');active.remove(id_)
                if kind=='start':check(id_ not in starts,'duplicate start');starts[id_]=row;campaigns[id_]=name.split('/')[0]
                elif kind=='finish':check(id_ not in finishes,'duplicate finish');finishes[id_]=row
                elif kind=='io_observation':io[id_]=row
            check(not active,'no active timed process at end of journal')
        check(set(starts)==set(finishes),'all observed native children completed')
        exit_counts={}
        for id_,row in finishes.items():
            check(row['argv']==starts[id_]['argv'],'argv identity');exit_counts[str(row['exit_code'])]=exit_counts.get(str(row['exit_code']),0)+1
            if campaigns[id_] in TIMED:timed_intervals.append((datetime.datetime.fromisoformat(starts[id_]['utc']),datetime.datetime.fromisoformat(row['utc']),host,campaigns[id_],id_))
            if row['exit_code']==0:
                native=json.loads(row['stdout']);check(native['status']=='pass','success JSON');cfg=json.loads(row['argv'][1]);value=native['result']
                if cfg.get('op')=='eval':
                    n=cfg.get('count',1000);shape=cfg.get('shape','chain');expected=None
                    if 'nodes' in cfg:
                        computed={}
                        for id_,op,a,b,width in sorted(cfg['nodes'],key=lambda node:node[0],reverse=True):
                            if op==0:answer=a
                            elif op==1:answer=None if computed[a] is None else computed[a]+b
                            elif op in [2,4]:answer=None if any(computed[x] is None for x in range(a,a+width)) else sum(computed[x] for x in range(a,a+width))
                            elif op==3:answer=None if computed[a] is None else computed[b if computed[a]%2==0 else width]
                            else:answer=None
                            computed[id_]=answer
                        expected=computed[0]
                    elif shape in ['chain','io']:expected=n
                    elif shape in ['fanin','fanout','stream']:expected=n*(n+1)//2
                    elif shape in ['hot','hot-io']:expected=2*n
                    elif shape=='branch':expected=17 if n%2==0 else 23
                    elif shape=='diamonds':expected=5*n
                    elif shape=='bipartite':expected=n*cfg.get('width',1000)*(cfg.get('width',1000)+1)//2
                    elif shape=='atomic':expected=17*n
                    if cfg.get('expect_io_error'):expected=None
                    for root in value['roots']:
                        if root['active']:
                            wanted=17 if root['request']>=1000 else expected
                            check(root['state']==(3 if wanted is None else 2),'independent terminal state')
                            if wanted is not None:check(root['value']==wanted,'independent graph value')
        # Every result row must match original unmodified process output and OS observer.
        def verify_rows(obj):
            if isinstance(obj,dict):
                if obj.get('kind')=='finish':
                    raw=finishes[obj['id']]
                    for key in ['argv','exit_code','stdout','stderr','process_wall_ns','os_peak_rss_bytes_at_completion']:check(obj[key]==raw[key],key)
                    check(obj['value']==json.loads(raw['stdout']),'native value equality')
                    check(obj['os_io']==io[obj['id']]['os_io'],'OS I/O equality')
                for child in obj.values():verify_rows(child)
            elif isinstance(obj,list):
                for child in obj:verify_rows(child)
        results={}
        for name in z.namelist():
            if name.count('/')==1 and name.endswith('/result.json') and not name.startswith('bootstrap'):
                data=load(name);check(data['status']=='pass',name);verify_rows(data);results[name.split('/')[0]]=data
            if name.count('/')==1 and name.endswith('/build.json'):
                build=load(name)
                for source,digest in build['sources'].items():check(sha(z.read(name.rsplit('/',1)[0]+'/source/'+source))==digest,'build source '+source)
        for required in ['scale-v2','p03-tune-v6','correctness-v2','correctness-v6-bloom','p03-lifetime-v6','p04-correctness-v4b','p04-scale-v4','p05-oracles-10k-v4','p05-scale-v4','p05-cancel-v5','p05-epoch-proof-v7','p05-epoch-scale-v7','p05-correctness-v8','p05-fairness-proof-v8','p05-fairness-scale-v8','p05-async-proof-v9','p05-async-scale-v9','correctness-v9-bloom','p03-lifetime-v9','p05-correctness-v9','p05-epoch-proof-v9']:
            check(required in results,'required study '+required)
        for name in ['correctness-v6-bloom','p03-tune-v6','p03-lifetime-v6']:
            for id_,start in starts.items():
                if '/'+name+'/' in start['argv'][1].replace('\\\\','/').replace('\\','/'):
                    check(start['environment_override'].get('PBE_ROCKS_BLOOM')=='1' or name=='correctness-v6-bloom','explicit Bloom environment')
        baseline=results['scale-v2']['rows'];tuned=results['p03-tune-v6']['rows'];p03={}
        for kind in ['sqlite','rocks']:
            original=[r for r in baseline if r['config']['backend']==kind and r['config']['op']=='read' and r['config'].get('inventory')==100000000 and r['config'].get('distribution')=='uniform' and r['config'].get('budget_mib',256)==256]
            selected=[r for r in tuned if r['config']['backend']==kind and r['name'].endswith('uniform-warmup-False')]
            check(len(original)==3 and len(selected)==3,'read blocks')
            lifecycle=[r for r in tuned if r['config']['backend']==kind and r['name'].startswith('lifecycle-')]
            commits=[r for r in lifecycle if r['config']['op']=='ingest']
            p03[kind]={'baseline_100m_uniform_ops_s':med([rate(r) for r in original]),'tuned_100m_uniform_ops_s':med([rate(r) for r in selected]),'tuned_100m_uniform_ops_s_all':[rate(r) for r in selected],'uniform_peak_rss_mib':max(map(rss,selected)),'mixed_nodes_s':med(list(map(rate,commits))),'mixed_nodes_s_min':min(map(rate,commits)),'lifecycle_process_seconds':[sum(r['process_wall_ns'] for r in lifecycle if r['name'].startswith(f'lifecycle-{block}-'))/1e9 for block in range(3)],'all_measured_peak_rss_mib':max(rss(r) for r in baseline+tuned if r['config']['backend']==kind)}
            p03[kind]['distributions']={d:med([rate(r) for r in tuned if r['config']['backend']==kind and r['name'].endswith(d+'-warmup-False')]) for d in ['uniform','sequential','zipf08','zipf12']}
        p03['profile_exceedances']=[{'name':r.get('name',r['config']),'rss_mib':rss(r),'budget_mib':r['config'].get('budget_mib',256)} for r in baseline+tuned if rss(r)>r['config'].get('budget_mib',256)]
        p03['lifecycle_sqlite_over_rocks']=med(p03['sqlite']['lifecycle_process_seconds'])/med(p03['rocks']['lifecycle_process_seconds'])
        p03['rows']=len(baseline)+len(tuned)
        p04data=results['p04-scale-v4'];p04rows=p04data['rows'];coldids={x['row_id'] for x in p04data['cold']};p04={}
        for cold in [False,True]:
            for chunks in [0,1,3,64]:
                rows=[r for r in p04rows if r['action']=='read' and len(r['config']['indices'])==chunks and (r['id'] in coldids)==cold]
                if not rows:continue
                for row in rows:check(v(row)['record_reads']==chunks+1 and v(row)['loaded_payload_bytes']==chunks*(1<<20),'selective read oracle')
                p04[f'{"guest_cold" if cold else "cache_uncontrolled"}_{chunks}_chunks']={'n':len(rows),'lookup_p95_ms':p95([v(r)['lookup']['lookup_ns'] for r in rows])/1e6,'operation_median_ms':med([v(r)['wall_ns'] for r in rows])/1e6,'peak_rss_mib':max(map(rss,rows))}
        p04['qualified_guest_cold']=sum(x['qualified'] for x in p04data['cold']);p04['root']=v(p04rows[0])['root']
        check('p05-scale-v4-recheck' in results,'full serial scale rerun');rows=results['p05-scale-v4-recheck']['rows'];p05={'sparse':{},'million':{},'ram_control':{},'primary_scale_campaign':'p05-scale-v4-recheck','original_scale_retained':'p05-scale-v4; cross-host wrapper boundary unqualified'}
        for demand in [1000,10000]:
            for requests in [1,64]:
                values={}
                for inventory in [1000000,10000000,100000000]:
                    rr=[r for r in rows if r['name'].startswith(f'sparse-{inventory}-{demand}-{requests}-')];check(len(rr)==3,'sparse blocks');values[str(inventory)]={'rss_median_mib':med(list(map(rss,rr))),'wall_median_ms':med([v(r)['wall_ns'] for r in rr])/1e6}
                values['rss_growth_100m_over_1m']=values['100000000']['rss_median_mib']/values['1000000']['rss_median_mib']-1;p05['sparse'][f'{demand}-{requests}']=values
        for r in rows:
            if r['name'].startswith('million-'):p05['million'][r['name']]={'seconds':v(r)['wall_ns']/1e9,'rss_mib':rss(r),'executed':v(r)['executed'],'max_wait_rows':v(r)['max_wait_rows']}
        for shape in ['chain','fanin','hot']:
            rr={r['config'].get('ram',False):r for r in rows if r['name'].startswith('control-'+shape+'-')};p05['ram_control'][shape]={'disk_over_ram':v(rr[False])['wall_ns']/v(rr[True])['wall_ns'],'disk_rss_mib':rss(rr[False]),'ram_rss_mib':rss(rr[True])}
        p05['cancel_v4_ms']=next(v(r)['cancellation_ns']/1e6 for r in rows if r['name']=='cancel-million-chain')
        for campaign in ['p05-cancel-v5','p05-epoch-scale-v7']:
            p05[campaign]={}
            for shape,event in [('chain',100000),('hot',100000),('hot',1900000)]:
                rr=[r for r in results[campaign]['rows'] if r['config']['shape']==shape and r['config']['cancel_at']==event];check(len(rr)==5,'cancel repetitions')
                p05[campaign][f'{shape}-{event}']={'cancel_median_ms':med([v(r)['cancellation_ns'] for r in rr])/1e6,'cancel_max_ms':max(v(r)['cancellation_ns'] for r in rr)/1e6,'stored_wait_rows':max(v(r).get('stored_wait_rows',0) for r in rr)}
                if campaign.endswith('v7'):p05[campaign][f'{shape}-{event}']['reap_max_ms']=max(v(r['reap'])['reclaim_ns'] for r in rr)/1e6
        fair=results['p05-fairness-scale-v8']['rows'];p05['fairness']={}
        for shape in ['chain','hot']:
            for policy in ['fifo','reserved']:
                ratios=[];latencies=[]
                for block in range(5):
                    isolated=next(r for r in fair if r['name']==f'{block}-isolated');r=next(r for r in fair if r['name']==f'{block}-{shape}-{policy}')
                    ratios.append(r['tiny_p95_ns']/(isolated['tiny_p95_ns']*8));latencies.append(r['tiny_p95_ns']/1e6)
                p05['fairness'][shape+'-'+policy]={'p95_ms_by_block':latencies,'normalized_ratio_by_block':ratios,'all_within_2x':max(ratios)<=2}
        p05['dense_shapes']={r['name']:{'seconds':v(r)['wall_ns']/1e9,'rss_mib':rss(r),'executed':v(r)['executed'],'expected':v(r)['expected']} for r in fair if r['name'] in ['bipartite-10m-edges','diamonds-100k']}
        p05['model_seeds']=results['p05-epoch-proof-v7']['model_seeds'];p05['model_checks']=results['p05-epoch-proof-v7']['model_checks']
        p05['oracle_cases']=len(results['p05-oracles-10k-v4']['cases'])
        async_rows=results['p05-async-scale-v9']['rows'];p05['async']={'seeds':results['p05-async-proof-v9']['seeds'],'profiles':{},'million_shared':{}}
        for cap in [64,128,256,512]:
            for workers in [1,4,8,16]:
                rr=[r for r in async_rows if r['config']['count']==256 and r['config']['budget_mib']==cap and r['config']['workers']==workers];check(len(rr)==3,'async blocks')
                for r in rr:check(v(r)['executed']==257 and v(r)['io_completed']==v(r)['worker_completed']==256,'one producer per I/O node')
                p05['async']['profiles'][f'{cap}-{workers}']={'median_ms':med([v(r)['wall_ns'] for r in rr])/1e6,'peak_rss_mib':max(map(rss,rr)),'observed_active_workers':max(v(r)['worker_peak_active'] for r in rr),'rss_within_profile':max(map(rss,rr))<=cap}
        r=next(r for r in async_rows if r['name']=='million-hot-io');check(v(r)['io_completed']==1 and v(r)['executed']==1000002,'shared I/O exact single flight');p05['async']['million_shared']={'seconds':v(r)['wall_ns']/1e9,'rss_mib':rss(r),'io_completed':v(r)['io_completed'],'executed':v(r)['executed']}
        p03['large_boundaries']=results['p03-boundaries-v9' if host=='windows' else 'p03-boundaries-v9b']['cases']
        io_summary={}
        if 'p03-io-v6' in results:
            for backend in ['sqlite','rocks']:
                rr=[r for r in results['p03-io-v6']['rows'] if r['config']['backend']==backend];canonical=sum(v(r)['stats']['logical_canonical_bytes'] for r in rr if r['config']['op']=='ingest');totals={}
                for r in rr:
                    for key,value in r['write_bytes'].items():totals[key]=totals.get(key,0)+value
                    for trace in r['traces']:check(sha(gzip.decompress(z.read('p03-io-v6/'+trace['file'])))==trace['uncompressed_sha256'],'trace digest')
                io_summary[backend]={'canonical_bytes':canonical,'components':totals,'syscall_write_amplification':sum(totals.values())/canonical}
        summary['hosts'][host]={'native_commands':len(finishes),'exit_counts':exit_counts,'result_campaigns':len(results),'p03':p03,'p04':p04,'p05':p05,'io':io_summary}
check(summary['hosts']['windows']['p04']['root']==summary['hosts']['wsl']['p04']['root'],'cross-host immutable root')
scripts={'scale.py':'scale-v2','p03_tune.py':'p03-tune-v6','p04_scale.py':'p04-scale-v4','p05_scale.py':'p05-scale-v4','p05_cancel.py':'p05-cancel-v5','p05_epoch.py':'p05-epoch-scale-v7','p05_fairness.py':'p05-fairness-scale-v8','p05_async.py':'p05-async-scale-v9'}
journal=[json.loads(line) for line in (HERE.parent/'activity/actions.jsonl').read_text(encoding='utf-8').splitlines()]
ends={row['id']:row for row in journal if row['kind']=='command_finished'};envelopes=[]
for row in journal:
    if row['kind']!='command_started':continue
    argv=row['argv']
    if '--host' not in argv or '--root' not in argv or '--proof-only' in argv:continue
    script=next((x.replace('\\','/').rsplit('/',1)[-1] for x in argv if x.replace('\\','/').rsplit('/',1)[-1] in scripts),None)
    if not script:continue
    host=argv[argv.index('--host')+1];campaign=argv[argv.index('--name')+1] if '--name' in argv and script=='p05_scale.py' else scripts[script]
    if campaign not in TIMED:continue
    check(row['id'] in ends,'host wrapper finished')
    if host=='windows':
        native=[r for r in timed_intervals if r[2]==host and r[3]==campaign];check(bool(native),'Windows native envelope');begin=min(r[0] for r in native);end=max(r[1] for r in native)
    else:
        # Windows parent bounds the WSL process without trusting guest UTC.
        begin=datetime.datetime.fromisoformat(row['started_at_utc']);end=datetime.datetime.fromisoformat(ends[row['id']]['finished_at_utc'])
    envelopes.append((begin,end,host,campaign,row['id']))
check(len(envelopes)==16,'eight serialized campaigns on two hosts');envelopes.sort();last=None
for envelope in envelopes:
    if last:check(envelope[0]>=last[1],f'host-clock campaign overlap: {last[2:]} / {envelope[2:]}')
    last=envelope
summary['serialized_timed_native_processes']=len(timed_intervals)
summary['timing_order_proof']={'method':'native journal start/finish causal order + Windows-host WSL wrapper envelopes and Windows native bounds','campaigns':len(envelopes),'guest_utc_backsteps':clock_backsteps}
summary['audit_checks']=checks
(HERE/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(json.dumps({'status':'pass','checks':checks,'commands':{h:d['native_commands'] for h,d in summary['hosts'].items()}}))
