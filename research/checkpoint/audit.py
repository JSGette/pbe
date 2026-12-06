"""Independent archive, native receipt, quota and aggregate verification."""
import argparse,hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0;results={};hostroots={};sources={}
p=argparse.ArgumentParser();p.add_argument('--host',choices=['windows','wsl']);args=p.parse_args();hosts=[args.host] if args.host else ['windows','wsl']
def require(value):
    global checks
    assert value;checks+=1
def parse(z,path):return json.loads(z.read(path))
def quota(cp):
    q=cp['quota'];m=q//4;w=m//2;t=32+(m//4//4096)*4120+(1<<20)
    require((m,w,t)==(cp['metadata_reserve'],cp['wal_cap'],cp['transaction_reserve']))
    require(cp['calls']==cp['actual']+cp['skipped'] and cp['errors']==0)
    require(cp['wal_peak']<=w and cp['metadata_peak']<=m and cp['owned_peak']<=q)
    require(512<=cp['sector_max']<=65536)
def envelope(e):
    fs=e['files'];q=e['quota'];m=q//4;p=sum(v for k,v in fs.items() if k.startswith('pack-'));meta=sum(fs.values())-p
    require(p==e['pack_bytes'] and meta==e['metadata_bytes']);require(p+m<=q and meta<=m and fs.get('index.db-wal',0)<=m//2)
for host in hosts:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive']
    require(archive.stat().st_size==manifest['archive_bytes']);require(hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        require(set(z.namelist())==set(manifest['files']));starts={};finishes={};sources[host]={}
        for path,metadata in manifest['files'].items():
            data=z.read(path);require(len(data)==metadata['bytes']);require(hashlib.sha256(data).hexdigest()==metadata['sha256'])
            if path.endswith('/commands.jsonl'):
                for line in data.splitlines():
                    r=json.loads(line)
                    if r['kind']=='start':require(r['id'] not in starts);starts[r['id']]=r
                    if r['kind']=='finish':
                        require(r['id'] in starts and r['id'] not in finishes);require(r['argv']==starts[r['id']]['argv']);require(r['exit_code'] in [0,2,86]);finishes[r['id']]=r
            if path.startswith('build-') and path.endswith('/build.json'):
                b=json.loads(data);prefix=path.rsplit('/',1)[0];sources[host][prefix]=b['sources']
                for name,digest in b['sources'].items():require(hashlib.sha256(z.read(prefix+'/source/'+name)).hexdigest()==digest)
                require(b['status']=='pass');require(b['binary']['sha256']==manifest['binary_hashes'][prefix.removeprefix('build-')])
                require(b['environment']['RUSTFLAGS']=='-C target-cpu=native')
                cargo=z.read(prefix+'/source/Cargo.toml');require(b'opt-level = 3' in cargo and b'lto = "fat"' in cargo)
                require(b'codegen-units = 1' in cargo and b'panic = "abort"' in cargo and b'incremental = false' in cargo)
                require(b['environment']['CFLAGS']==('/O2 /Ob3 /arch:AVX2' if host=='windows' else '-O3 -march=native -mtune=native'))
                if prefix in ['build-cp0','build-cp1','build-cp2']:
                    version=prefix.removeprefix('build-');prepared=parse(z,'checkpoint-source-'+version+'.json')
                    require(prepared['sources']==b['sources'] and prepared['mode']==int(version[-1]))
                    require(f'pub const CHECKPOINT_MODE:u64={int(version[-1])};'.encode() in z.read(prefix+'/source/src/checkpoint_policy.rs'))
            if path.endswith('/provenance.json'):
                p=json.loads(data);prefix=path.rsplit('/',1)[0]
                for key,directory in [('sources','harness'),('namespace_sources','namespace-harness'),('checkpoint_sources','checkpoint-harness')]:
                    for name,digest in p.get(key,{}).items():require(hashlib.sha256(z.read(prefix+'/'+directory+'/'+name)).hexdigest()==digest)
        require(starts.keys()==finishes.keys())
        for path in z.namelist():
            if not path.endswith('/rows.json'):continue
            for r in parse(z,path):
                f=finishes[r['id']];require(f['exit_code']==r['exit_code']);require(f['stdout']==r['stdout']);require(f['process_wall_ns']==r['process_wall_ns']);require(f['os_peak_rss_bytes_at_completion']==r['os_peak_rss_bytes_at_completion'])
                if r['exit_code']==0:require(json.loads(f['stdout'])==r['value'])
        prefix=f'checkpoint-{host}-comparison';samples=parse(z,prefix+'/samples.json');done=parse(z,prefix+'/complete.json');require(done['status']=='pass' and done['samples']==len(samples)==265)
        summary=json.loads((HERE/(host+'-summary.json')).read_text());require(summary==parse(z,prefix+'/summary.json'))
        rows={v:parse(z,f'checkpoint-{host}-{v}-benchmark/rows.json') for v in ['n6a','cp0','cp1','cp2']};hostroots[host]={};tails={}
        for s in samples:
            r=rows[s['version']][s['row']];require(r['exit_code']==0);require(s['native_ns']==r['value']['native_ns']);require(s['rss']==r['os_peak_rss_bytes_at_completion']>0);require(s['result']==r['value']['result']['result']);require(s['phase_trace']==r['value']['result'].get('phase_trace'));require(s['checkpoint']==r['value']['result'].get('checkpoint'));require(s['result']['stats']['pending_bytes_peak']<=1<<20)
            require(s['before']==summary['seeds'][f"{s['group']}-{s['count']}"]['inventory']);require(r['config']['generation']==1 and r['config']['head']=='main')
            key=(s['group'],s['count'],s['k']);hostroots[host].setdefault(key,set()).add(json.dumps(s['result'],sort_keys=True))
            if s['checkpoint']:quota(s['checkpoint']);require(s['checkpoint']['mode']==int(s['version'][-1]))
            if s['study']=='tail':tails.setdefault(s['block'],[]).append(s['result'])
        require(all(len(v)==1 for v in hostroots[host].values()));require(len(tails)==30 and all(len(v)==3 and v[0]==v[1]==v[2] for v in tails.values()))
        for g in summary['groups']:
            key=tuple(g[k] for k in ['study','version','group','count','k']);ss=[s for s in samples if tuple(s[k] for k in ['study','version','group','count','k'])==key];count=30 if g['study']=='tail' else 5
            require(len(ss)==count and {s['block'] for s in ss}==set(range(count)));rr=[rows[g['version']][s['row']] for s in ss]
            vals=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss])
            for name in ss[0]['result']['stats']:vals[name]=[s['result']['stats'][name] for s in ss]
            for phase in ss[0]['phase_trace']:vals['phase_'+phase+'_ms']=[s['phase_trace'][phase]['ns']/1e6 for s in ss]
            if ss[0]['checkpoint']:
                for name,value in ss[0]['checkpoint'].items():
                    if isinstance(value,(int,float)):vals['checkpoint_'+name]=[s['checkpoint'][name] for s in ss]
            require(g['metrics']=={k:dict(min=min(v),median=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v),values=v) for k,v in vals.items()})
        require(len(summary['groups'])==38)
        qualification={}
        for v in ['cp0','cp1','cp2']:
            prefixq=f'checkpoint-{host}-{v}-qualification';q=parse(z,prefixq+'/complete.json');require(q['status']=='pass' and q['cases']==56);require(q['calls']==len(parse(z,prefixq+'/rows.json')));qualification[v]=q
            pinned=parse(z,prefixq+'/pinned-events.json');idle=parse(z,prefixq+'/idle-events.json')
            require(pinned[-1].get('rejected') is True);require(len(pinned)>=(2 if v=='cp0' else 3));actual=0
            for event in pinned+idle:
                envelope(event['inventory'])
                if 'metrics' in event:quota(event['metrics']);require(event['metrics']['mode']==int(v[-1]))
            for event in idle:actual+=event['metrics']['actual']
            require(actual>=2)
            cases=parse(z,prefixq+'/qualification.json')
            require(len(cases)==56 and all(c['status']=='pass' for c in cases))
            for case in cases:
                if 'metrics' in case:quota(case['metrics'])
                if 'crash_inventory' in case:envelope(case['crash_inventory'])
            require(sum(c['case']=='active-wal-crash-recovery' for c in cases)==5)
            require(sum(c['case']=='forced-checkpoint-crash' for c in cases)==2)
            require(any(c['case']=='quota-equation-matrix' and c['quotas']==4065 for c in cases))
        cc=parse(z,prefix+'/checks.json');require(cc==summary['checks']);require(sum(r['check']=='seed-full-audit' for r in cc)==5);require(sum(r['check']=='final-full-audit' for r in cc)==9)
        results[host]=dict(files=len(manifest['files']),native_command_receipts=len(finishes),nonzero_receipts=sum(r['exit_code']!=0 for r in finishes.values()),samples=265,qualification=qualification,full_tree_audits=14)
if not args.host:require(hostroots['windows']==hostroots['wsl']);require(sources['windows']==sources['wsl'])
result=dict(status='pass',checks=checks,hosts=results,cross_host_roots_and_algorithm_counters='not-run' if args.host else 'equal',cross_host_source_bytes='not-run' if args.host else 'equal',scope='archive/source/harness hashes, native receipts, sample bindings, measured quota envelopes, all aggregates, qualification and physical full-entry audit receipts; no production gate claim')
(HERE/((args.host+'-' if args.host else '')+'audit-result.json')).write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
