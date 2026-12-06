"""Independent stdlib audit of frozen quota evidence; no live fixtures required."""
import functools,hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;REPO=HERE.parents[1];MiB=1<<20;checks=0
def check(ok,why='check failed'):
    global checks
    checks+=1
    if not ok:raise AssertionError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
@functools.lru_cache(maxsize=256)
def expected(i,n):
    prefix=i.to_bytes(8,'little')+bytes(8);cycle=bytes((37*i+j)%251 for j in range(251))
    return sha(prefix+(cycle*((n-16+250)//251))[:n-16])
def tree(value):
    if isinstance(value,dict):
        if all(k in value for k in ['quota','pack_bytes','metadata_bytes','charged_bytes','owned_file_bytes','files']):
            pack=sum(v for k,v in value['files'].items() if k.startswith('pack-'));meta=sum(value['files'].values())-pack
            check(pack==value['pack_bytes'] and meta==value['metadata_bytes'])
            check(pack+meta==value['owned_file_bytes'] and pack+8*MiB==value['charged_bytes'])
            check(meta<=8*MiB and value['charged_bytes']<=value['quota'])
        if all(k in value for k in ['id','generation','offset','bytes','sha256']):check(value['sha256']==expected(value['id'],value['bytes']))
        for v in value.values():tree(v)
    elif isinstance(value,list):
        for v in value:tree(v)
def quantile(values,p):return sorted(values)[math.ceil(len(values)*p)-1]
def stats(values,scale=1):return dict(n=len(values),p50=statistics.median(values)/scale,p95=quantile(values,.95)/scale,max=max(values)/scale)
report={'hosts':{},'scope':'bounded pack adapter; logical file lengths, not physical volume quota; G2/M0 incomplete'}
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text(encoding='utf-8'));raw=(HERE/'evidence'/manifest['archive']).read_bytes()
    check(len(raw)==manifest['archive_bytes'] and sha(raw)==manifest['archive_sha256'])
    with zipfile.ZipFile(HERE/'evidence'/manifest['archive']) as z:
        check(set(z.namelist())==set(manifest['files']));files={name:z.read(name) for name in z.namelist()}
    for name,data in files.items():check(len(data)==manifest['files'][name]['bytes'] and sha(data)==manifest['files'][name]['sha256'],name)
    supplement=json.loads((HERE/'evidence'/f'{host}-boundary-manifest.json').read_text(encoding='utf-8'))
    raw=(HERE/'evidence'/supplement['archive']).read_bytes();check(sha(raw)==supplement['archive_sha256'] and len(raw)==supplement['archive_bytes'])
    with zipfile.ZipFile(HERE/'evidence'/supplement['archive']) as z:
        check(set(z.namelist())==set(supplement['files']))
        for name in z.namelist():
            data=z.read(name);check(sha(data)==supplement['files'][name]['sha256'] and len(data)==supplement['files'][name]['bytes'])
            if name in files:check(data==files[name])
            files[name]=data
    def read(name):return json.loads(files[name])
    for v in ['q1','q2','q3','q4']:
        b=read(f'build-{v}/build.json')
        check(b['status']==('running' if v=='q1' else 'pass'))
        if v=='q1':check(b['commands'][-1]['exit_code']==101)
        for name,digest in b['sources'].items():check(sha(files[f'build-{v}/source/{name}'])==digest,name)
        check(files[f'build-{v}/source/src/storage.rs']==files['build-v9/source/src/storage.rs']+b'\ninclude!("quota_storage.rs");\n')
        for cmd in b['commands']:
            prefix='version' if cmd['argv'][0]=='rustc' else 'build'
            for stream in ['stdout','stderr']:check(sha(files[f'build-{v}/{prefix}.{stream}.txt'])==cmd[stream+'_sha256'])
    for name in ['quota.rs','quota_storage.rs']:check(files[f'build-q4/source/src/{name}']==(HERE/name).read_bytes())
    for name in files:
        if name.endswith('/provenance.json'):
            provenance=read(name);prefix=name.rsplit('/',1)[0]
            for path,digest in provenance['sources'].items():check(sha(files[f'{prefix}/harness/{path}'])==digest)
    finishes={};configs={};ios={};processes=0;interactive=0;concurrent=0;utc_backsteps=[]
    for name,data in files.items():
        if not name.endswith('/commands.jsonl'):continue
        active={};holders={};pending=None;producers={};previous=None
        for row in map(json.loads,data.splitlines()):
            if previous and row['utc']<previous:utc_backsteps.append(dict(journal=name,utc=row['utc'],previous=previous))
            previous=row['utc'];kind=row['kind']
            if kind=='start':check(not active);active[row['id']]=row
            elif kind=='finish':
                check(row['id'] in active);start=active.pop(row['id']);check(start['argv']==row['argv']);processes+=1
                finishes[row['id']]=row;cfg=json.loads(row['argv'][1]);configs[row['id']]=cfg
                if row['stdout']:
                    v=json.loads(row['stdout']);check((row['exit_code']==0)==(v['status']=='pass'));tree(v)
                    if v['status']=='pass' and cfg.get('op')=='quota':
                        if cfg['action']=='put':check(v['result']['result']['sha256']==expected(cfg.get('id',0),cfg.get('bytes',MiB)))
                        if cfg['action']=='read':check(v['result']['result']['value']['sha256']==expected(cfg.get('id',0),v['result']['result']['value']['bytes']))
                else:check(row['exit_code']==86)
            elif kind=='io_observation':ios[row['id']]=row['os_io']
            elif kind=='interactive_start':pending=json.loads(row['argv'][1])
            elif kind=='interactive_stdout':
                v=row['value'];tree(v)
                if v.get('ready'):check(pending is not None);holders[row['pid']]=pending;pending=None
                cfg=holders[row['pid']]
                if cfg['action']=='hold':
                    payload=v.get('value',v)
                    if 'sha256' in payload:check(payload['sha256']==expected(cfg.get('id',0),payload['bytes']))
            elif kind=='interactive_finish':check(row['pid'] in holders);holders.pop(row['pid']);interactive+=1;check(row['killed'] or row['exit_code']==0)
            elif kind=='concurrent_start':producers[row['id']]=json.loads(row['argv'][1])
            elif kind=='concurrent_finish':
                cfg=producers.pop(row['id']);v=json.loads(row['stdout']);concurrent+=1;tree(v)
                if row['exit_code']==0:check(v['result']['result']['sha256']==expected(cfg['id'],MiB))
                else:check(row['exit_code']==2 and 'Backpressure' in v['error'])
        check(not active and not holders and not producers,(name,'incomplete process journal'))
    for name in files:
        if not name.endswith('/rows.json'):continue
        for row in read(name):
            native=finishes[row['id']];check(all(row[k]==v for k,v in native.items() if k!='utc'))
            check(row['config']==configs[row['id']] and row['os_io']==ios[row['id']])
            if row['stdout']:check(row['value']==json.loads(row['stdout']))
            q=row['config'].get('quota')
            if q is None:
                path=row['config']['path'].replace('\\','/').split('/')[-1];folder=name.rsplit('/',1)[0];q=read(f'{folder}/{path}/quota.json')['quota']
            for sample in [*row['length_observations'],row['after']]:
                check(sum(sample['files'].values())==sample['total'] and sample['total']<=q)
                check(sum(v for k,v in sample['files'].items() if k.startswith('pack-'))==sample['packs'])
    proof=read('quota-proof-v3/result.json');bench=read('quota-bench-v1/result.json');build=read('build-q4/build.json')
    check(proof['status']==bench['status']=='pass' and proof['binary_sha256']==bench['binary_sha256']==build['binary']['sha256'])
    check(proof['case_count']==len(proof['cases'])==19 and proof['calls']==217)
    check(bench['blocks']==5 and bench['rows']==340 and bench['polling_observer'] is False)
    boundary=read('quota-boundary-v1/result.json');tree(boundary)
    check(boundary['status']=='pass' and boundary['binary_sha256']==build['binary']['sha256'] and boundary['calls']==13)
    check(boundary['at_limit']['packs']==8*MiB and boundary['reclaimed']['reclaimed_bytes']==6*MiB)
    check({k:v for k,v in boundary['at_limit']['files'].items() if k.startswith('pack-')}=={k:v for k,v in boundary['rejected_after']['files'].items() if k.startswith('pack-')})
    check([r['id'] for r in boundary['catalog']]==[2,3,999])
    tree(proof);tree(bench);cases=proof['cases'];retention=[]
    for case in cases:
        kind=case['case']
        if kind=='two-readers-bounded-retention':
            q=case['quota_mib'];n=(q-8)//2
            check(case['gc']['reclaimed_bytes']==n*MiB and case['retained_migration']['pack_bytes']==(n+n//2)*MiB)
            check([r['id'] for r in case['catalog']]==[*range(n//2,n),999]);retention.append(case)
        elif kind=='publication-fault':check(case['committed']==(case['fault']=='after_index_commit'));check(case['trimmed']==(MiB if case['fault'] in ['after_pack_write','after_pack_sync','before_index_commit'] else 0))
        elif kind=='relocation-tail-fault':check(case['recovery']['trimmed_uncommitted_bytes']==(0 if case['committed'] else 2*MiB));check([r['id'] for r in case['catalog']]==list(range(4,8)))
        elif kind=='resumable-relocation':check(case['resumed']['moved']==(4 if case['fault']=='quota_after_relocation_start' else 2))
        elif kind=='checkpoint-backpressure':check(case['blocked_wall_ns']<1e9)
        elif kind=='reservation-cancel-and-owner-death':check(len(case['cancel_ns'])==5 and max(case['cancel_ns'])<1e9)
        elif kind=='metadata-arena-full':check('full' in case['index_result']['stopped'].lower() and case['inventory']['files']['index.db']<=512*4096)
        elif kind=='concurrent-producers':check(len(case['accepted'])==4 and case['sampled_peak']<=16*MiB)
        elif kind=='legacy-active-pack-quota-counterexample':check(case['inventory']['packs']==32*MiB and case['inventory']['total']>case['candidate_total_quota'])
        else:check(False,kind)
    metrics=[];rows={r['id']:r for r in read('quota-bench-v1/rows.json')}
    for q in [16,32,64]:
        for category in sorted({m['category'] for m in bench['measurements']}):
            selected=[m for m in bench['measurements'] if m['quota_mib']==q and m['category']==category]
            check({m['block'] for m in selected}==set(range(5)))
            item=dict(quota_mib=q,category=category)
            if category=='cancel-reservation':item['roundtrip_ms']=stats([m['roundtrip_ns'] for m in selected],1e6)
            else:
                rr=[rows[m['id']] for m in selected];check(len(rr)==(5*(q-8)//2 if category=='put-1mib' else 5))
                item.update(native_ms=stats([r['value']['native_ns'] for r in rr],1e6),process_ms=stats([r['process_wall_ns'] for r in rr],1e6),cpu_ms=stats([r['os_process_cpu_ns'] for r in rr],1e6),peak_rss_mib=max(r['os_peak_rss_bytes_at_completion'] for r in rr)/MiB)
            metrics.append(item)
    primary=read('quota-proof-v3/rows.json');peaks={q:max(s['total'] for r in primary if f'held-{q}' in r['config']['path'] for s in [*r['length_observations'],r['after']]) for q in [16,32,64]}
    boundary_peak=max(s['total'] for r in read('quota-boundary-v1/rows.json') for s in [*r['length_observations'],r['after']]);peaks[16]=max(peaks[16],boundary_peak)
    report['hosts'][host]=dict(process_receipts=processes,interactive_processes=interactive,concurrent_processes=concurrent,proof_cases=19,supplemental_cases=1,proof_calls=217,boundary_calls=13,bench_calls=340,boundary=boundary,
        metrics=metrics,retention=retention,primary_sampled_peaks=peaks,checkpoint_reject_ms=next(c['blocked_wall_ns']/1e6 for c in cases if c['case']=='checkpoint-backpressure'),
        metadata=next(c for c in cases if c['case']=='metadata-arena-full'),negative_control=next(c['inventory'] for c in cases if c['case']=='legacy-active-pack-quota-counterexample'),utc_backsteps=utc_backsteps)
journal=list(map(json.loads,(REPO/'research/activity/actions.jsonl').read_text(encoding='utf-8').splitlines()));starts={r['id']:r for r in journal if r['kind']=='command_started'}
envelopes=[]
for host in ['windows','wsl']:
    matches=[{**starts[r['id']],**r} for r in journal if r['kind']=='command_finished' and starts[r['id']]['action']=='quota-bench-'+host]
    check(len(matches)==1 and matches[0]['exit_code']==0);envelopes.append(matches[0])
check(envelopes[0]['finished_at_utc']<envelopes[1]['started_at_utc'])
report['serial_envelopes']=envelopes;report['audit_checks']=checks
(HERE/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(dict(status='pass',checks=checks,hosts={h:{k:v for k,v in x.items() if k in ['process_receipts','interactive_processes','concurrent_processes','proof_cases','proof_calls','bench_calls','primary_sampled_peaks','checkpoint_reject_ms']} for h,x in report['hosts'].items()})))
