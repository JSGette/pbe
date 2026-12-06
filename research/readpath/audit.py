"""Independent stdlib audit: immutable bytes, raw receipts, identities and summaries."""
import functools,gzip,hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;REPO=HERE.parents[1];checks=0
def check(condition,detail='check failed'):
    global checks
    checks+=1
    if not condition:raise AssertionError(detail)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def identity(kind,data,refs):
    kind=kind.encode();return sha(b'PBE/native-slice/record/v1\0'+len(kind).to_bytes(8,'little')+kind+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little')+b''.join(x.encode() for x in refs))
@functools.lru_cache(maxsize=64)
def chunk(i):
    cycle=bytes((37*i+j)%251 for j in range(251));n=2**20-16
    return i.to_bytes(8,'little')+bytes(8)+(cycle*((n+250)//251))[:n]
@functools.lru_cache(maxsize=16)
def selected_digest(indices):
    h=hashlib.sha256()
    for i in indices:h.update(chunk(i))
    return h.hexdigest()
def q(values,p):return sorted(values)[math.ceil(len(values)*p)-1]
def latency(samples):
    acq=[v['lookup']['lookup_ns']/1e6 for v in samples];total=[v['wall_ns']/1e6 for v in samples]
    return dict(n=len(samples),acquire_p50_ms=statistics.median(acq),acquire_p95_ms=q(acq,.95),acquire_p99_ms=q(acq,.99),acquire_max_ms=max(acq),total_p50_ms=statistics.median(total),total_p95_ms=q(total,.95),release_p50_ms=statistics.median(v['release_ns']/1e6 for v in samples))
report={'hosts':{},'scope':'P04 layout/local-lifetime experiment; not full G2 qualification'}
for host in ['windows','wsl']:
    m=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text(encoding='utf-8'));archive=HERE/'evidence'/m['archive'];check(sha(archive.read_bytes())==m['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        check(set(z.namelist())==set(m['files']));files={name:z.read(name) for name in z.namelist()}
    for name,value in files.items():check(sha(value)==m['files'][name]['sha256'] and len(value)==m['files'][name]['bytes'],name)
    def read(name):return json.loads(files[name])
    for version in ['rp1','rp2','rp3']:
        b=read(f'build-{version}/build.json');check(b['status']=='pass')
        for path,digest in b['sources'].items():check(sha(files[f'build-{version}/source/{path}'])==digest,path)
        check(b['sources']['src/reference/store.rs']=='a434f8ed2787cfbb6ab4611c60a67c90ffef2f9b052a5538376697f24f079ecc')
    check(files['build-rp3/source/src/read_epoch.rs']==(HERE/'read_epoch.rs').read_bytes())
    raw_roots={};finish={};io={};configs={};processes=0;native_samples=0;utc_backsteps=[]
    for name,data in files.items():
        if not name.endswith('/native/commands.jsonl'):continue
        active={};previous=None
        for row in map(json.loads,data.splitlines()):
            if previous and row.get('utc','')<previous:utc_backsteps.append(dict(journal=name,utc=row['utc'],previous=previous))
            previous=row.get('utc',previous)
            kind=row['kind']
            if kind=='start':check(not active,(name,'overlapping measured commands'));active[row['id']]=row
            elif kind=='finish':
                check(row['id'] in active);start=active.pop(row['id']);check(start['argv']==row['argv'])
                check(row['id'] not in finish);finish[row['id']]=row;config=json.loads(row['argv'][1]);configs[row['id']]=config;processes+=1
                value=json.loads(row['stdout']);check((row['exit_code']==0)==(value['status']=='pass'))
                if value['status']!='pass':continue
                if config.get('op')=='p04' and config.get('action')=='seed':
                    ids=[identity('blob',chunk(i),[]) for i in range(config['count'])]
                    payload=canonical(dict(type='chunks-v1',chunks=ids,chunk_bytes=2**20));root=identity('target',payload,ids)
                    check(value['result']['root']==root and value['result']['chunks']==ids);raw_roots[root]=sha(payload)
            elif kind=='io_observation':io[row['id']]=row['os_io']
        check(not active,(name,'incomplete measured command'))
    # Deep fixture roots are recomputed from independent canonical input receipts.
    for campaign in ['readpath-scale-v1','readpath-scale-v2']:
        source=read(campaign+'/deep-source-receipt.json')
        for v in source['roots'].values():
            payload=canonical(v['value']);check(identity('target',payload,v['refs'])==v['id']);raw_roots[v['id']]=sha(payload)
    for key,row in finish.items():
        config=configs[key];value=json.loads(row['stdout'])
        if value['status']!='pass':continue
        if config.get('op')=='readpath' and config.get('action','read')=='read':
            samples=value['result']['samples'];check(len(samples)==config.get('iterations',1))
            indices=tuple(config.get('indices',[]));mode=config.get('mode','epoch')
            for sample in samples:
                check(sample['root'] in raw_roots);check(sample['record_reads']==1+len(indices))
                expected=raw_roots[sample['root']] if config.get('raw') else selected_digest(indices)
                check(sample['consumed']['digest']==expected)
                access=sample['lookup']['sql_access'];check(access['denied']==0)
                check(access['reads']=={'bindings':4,'records':5 if mode=='durable' else 4})
                check(access['writes']==({'leases':1} if mode=='durable' else {}))
                check(sample['wall_ns']>=sample['lookup']['lookup_ns']+sample['release_ns']);native_samples+=1
        elif config.get('op')=='p04' and config.get('action')=='read':
            v=value['result'];check(v['root'] in raw_roots);indices=tuple(config.get('indices',[]));check(v['digest']==selected_digest(indices));check(v['record_reads']==1+len(indices));native_samples+=1
    for name,data in files.items():
        if not name.endswith('/result.json'):continue
        result=json.loads(data)
        for row in result.get('rows',[]):
            if 'id' not in row:continue
            original=finish[row['id']]
            for field in ['stdout','exit_code','process_wall_ns','os_process_cpu_ns','os_peak_rss_bytes_at_completion']:
                check(row[field]==original[field],(name,field))
            check(row['value']==json.loads(original['stdout']));check(row['os_io']==io[row['id']])
    proof=read('readpath-proof-v4/result.json');check(proof['count']==108 and len(proof['cases'])==108)
    check(proof['model_assertions']==2000000 and sum(proof['model_event_counts'].values())==1000000)
    check(proof['binary']==read('build-rp3/build.json')['binary'])
    layout=read('readpath-layout-v2/result.json');check(len(layout['rows'])==42)
    layouts=[]
    for n in [0,1,3,64]:
        for mode in ['without-rowid','rowid']:
            rr=[r for r in layout['rows'] if r['action']=='read' and r['layout']==mode and len(r['config']['indices'])==n];check(len(rr)==5)
            vv=[r['value']['result'] for r in rr]
            layouts.append(dict(layout=mode,chunks=n,acquire_p50_ms=statistics.median(v['lookup']['lookup_ns'] for v in vv)/1e6,integrity_p50_ms=statistics.median(v['lookup']['integrity_ns'] for v in vv)/1e6,
                read_bytes=statistics.median(r['os_io']['read_bytes'] for r in rr),read_chars=statistics.median(r['os_io'].get('read_chars',0) for r in rr),total_p50_ms=statistics.median(v['wall_ns'] for v in vv)/1e6))
    scale=read('readpath-scale-v2/result.json');check(scale['status']=='pass');check(scale['binary']==proof['binary']);check(len(scale['rows'])==(135 if host=='windows' else 165))
    scales=[]
    for shape in scale['fixtures']:
        for mode in ['durable','epoch','epoch-short']:
            rr=[r for r in scale['rows'] if r['shape']==shape and r['mode']==mode and r['arm']=='repeated'];check(len(rr)==5)
            samples=[s for r in rr for s in r['value']['result']['samples'][1:]];first=[r['value']['result']['samples'][0] for r in rr]
            scales.append(dict(shape=shape,mode=mode,warm=latency(samples),first=latency(first),block_p95_ms=[latency(r['value']['result']['samples'][1:])['acquire_p95_ms'] for r in rr],
                rss_max_mib=max(r['os_peak_rss_bytes_at_completion'] for r in rr)/2**20,open_p50_ms=statistics.median(r['value']['result']['open_ns'] for r in rr)/1e6,
                process_wall_p50_ms=statistics.median(r['process_wall_ns'] for r in rr)/1e6,os_cpu_p50_ms=statistics.median(r['os_process_cpu_ns'] for r in rr)/1e6))
    chunks=[]
    for mode in ['durable','epoch','epoch-short']:
        for n in [0,1,3,64]:
            rr=[r for r in scale['rows'] if r['arm']=='fresh-chunks' and r['mode']==mode and len(r['indices'])==n];check(len(rr)==5)
            chunks.append(dict(mode=mode,chunks=n,**latency([r['value']['result']['samples'][0] for r in rr]),rss_max_mib=max(r['os_peak_rss_bytes_at_completion'] for r in rr)/2**20))
    colds=[]
    for row in scale['cold']:
        check(row['qualified'] and all(x['resident_pages']==0 for x in row['receipts']))
    for shape in ['small','chunks']:
        for mode in ['durable','epoch','epoch-short']:
            rr=[r for r in scale['rows'] if r['shape']==shape and r['mode']==mode and r['arm']=='guest-cold']
            if rr:colds.append(dict(shape=shape,mode=mode,**latency([r['value']['result']['samples'][0] for r in rr])))
    retention=read('readpath-retention-v2/result.json');check(retention['status']=='pass' and retention['binary']==proof['binary']);check(len(retention['rows'])==18)
    for mode in ['durable','epoch','epoch-short']:
        rows={r['phase']:r for r in retention['rows'] if r['mode']==mode}
        check(rows['held-after-32mib-writes']['records']==35)
        check(rows['held-after-gc']['records']==(3 if mode=='durable' else 35))
        check(rows['released-after-gc']['records']==0 and rows['after-checkpoint']['sizes']['-wal']==0)
    report['hosts'][host]=dict(process_receipts=processes,verified_read_responses=native_samples,proof_cases=proof['count'],model_assertions=proof['model_assertions'],
        race_admitted=sum(c.get('admitted',False) for c in proof['cases']),race_total=sum(c['case']=='admission-unbind-gc-race' for c in proof['cases']),
        layout=layouts,primary_scale=scales,fresh_chunks=chunks,guest_cold=colds,cold_qualified=len(scale['cold']),retention=retention['rows'],utc_backsteps=utc_backsteps,
        source_fixture=scale['fixture_copy'],primary_rows=len(scale['rows']),primary_responses=sum(len(r['value']['result']['samples']) for r in scale['rows']))
# Windows host timestamps establish cross-host serialization, independent of WSL UTC.
journal=list(map(json.loads,(REPO/'research/activity/actions.jsonl').read_text(encoding='utf-8').splitlines()))
starts={r['id']:r for r in journal if r['kind']=='command_started'}
completed=[{**starts[r['id']],**r} for r in journal if r['kind']=='command_finished']
envelopes=[]
for prefix in ['p04-layout-v2','epoch-read-scale','short-epoch-scale']:
    pair=[]
    for host in ['windows','wsl']:
        rows=[r for r in completed if r.get('action')==prefix+'-'+host]
        check(len(rows)==1 and rows[0]['exit_code']==0);pair.append(rows[0])
    check(pair[0]['finished_at_utc']<pair[1]['started_at_utc']);envelopes.append(dict(campaign=prefix,windows_end=pair[0]['finished_at_utc'],wsl_start=pair[1]['started_at_utc']))
recovery=REPO/'research/activity/recovery/readpath-20261206'
fix=json.loads((recovery/'reconstruction.json').read_text(encoding='utf-8'));compressed=(recovery/'original-actions.jsonl.gz').read_bytes();original=gzip.decompress(compressed)
check(sha(compressed)==fix['compressed_sha256'] and sha(original)==fix['original_sha256'])
lines=original.splitlines(keepends=True);i=fix['replaced_line_1based']-1;check(lines[i].decode()==fix['damaged_line'])
lines[i]=(json.dumps(fix['reconstructed_start'],ensure_ascii=False,sort_keys=True)+'\n').encode();repaired=b''.join(lines)
check(sha(repaired)==fix['repaired_prefix_sha256'] and len(repaired)==fix['repaired_prefix_bytes'])
check((REPO/'research/activity/actions.jsonl').read_bytes().startswith(repaired))
stress_hosts={}
for host,suffix in [('windows',''),('wsl','-wsl')]:
    jp=json.loads((HERE/f'journal-proof{suffix}.json').read_text(encoding='utf-8'))
    compressed=(HERE/f'evidence/journal-stress{suffix}.jsonl.gz').read_bytes();raw=gzip.decompress(compressed)
    check(jp['status']=='pass' and jp['writers']==8 and jp['rows']==1600)
    check(len(jp['commands'])==8 and all(c['exit_code']==0 for c in jp['commands']))
    check(sha(compressed)==jp['compressed_sha256'] and sha(raw)==jp['raw_sha256'] and len(raw)==jp['raw_bytes'])
    check(sha((REPO/'research/harness/run_logged.py').read_bytes())==jp['source_sha256'])
    stress=list(map(json.loads,raw.splitlines()));check(len(stress)==1600 and len({r['id'] for r in stress})==1600)
    check({(r['writer'],r['sequence']) for r in stress}=={(i,j) for i in range(8) for j in range(200)})
    for row in stress:check(row['payload']=='Жx'*5000)
    stress_hosts[host]=dict(concurrent_writers=8,stress_rows=1600,source_sha256=jp['source_sha256'])
report['journal_recovery']=dict(reconstructed_readonly_start=fix['reconstructed_start']['id'],original_preserved=True,other_lines_unchanged=True,stress_hosts=stress_hosts)
report['serialized_host_envelopes']=envelopes;report['audit_checks']=checks
(HERE/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(dict(status='pass',checks=checks,hosts={h:{k:v for k,v in x.items() if k in ['process_receipts','verified_read_responses','proof_cases','model_assertions','primary_rows','primary_responses','cold_qualified']} for h,x in report['hosts'].items()})))
