"""Independent readback of committed evidence, command receipts and aggregates."""
import hashlib,json,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0;results={};roots={}
def require(value):
    global checks
    assert value;checks+=1
def parse(z,path):return json.loads(z.read(path))
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive']
    require(archive.stat().st_size==manifest['archive_bytes']);require(hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        require(set(z.namelist())==set(manifest['files']));starts={};finishes={}
        for path,metadata in manifest['files'].items():
            data=z.read(path);require(len(data)==metadata['bytes']);require(hashlib.sha256(data).hexdigest()==metadata['sha256'])
            if path.endswith('/commands.jsonl'):
                for line in data.splitlines():
                    r=json.loads(line)
                    if r['kind']=='start':require(r['id'] not in starts);starts[r['id']]=r
                    if r['kind']=='finish':
                        require(r['id'] in starts and r['id'] not in finishes);require(r['argv']==starts[r['id']]['argv']);require(r['exit_code'] in [0,2,86]);finishes[r['id']]=r
            if path.startswith('build-') and path.endswith('/build.json'):
                b=json.loads(data);prefix=path.rsplit('/',1)[0]
                for name,digest in b['sources'].items():require(hashlib.sha256(z.read(prefix+'/source/'+name)).hexdigest()==digest)
                require(b['binary']['sha256']==manifest['binary_hashes'][prefix.removeprefix('build-')])
            if path.endswith('/provenance.json'):
                p=json.loads(data);prefix=path.rsplit('/',1)[0]
                for key,directory in [('sources','harness'),('namespace_sources','namespace-harness'),('optimization_sources','optimization-harness')]:
                    for name,digest in p.get(key,{}).items():require(hashlib.sha256(z.read(prefix+'/'+directory+'/'+name)).hexdigest()==digest)
        require(starts.keys()==finishes.keys())
        for path in z.namelist():
            if not path.endswith('/rows.json'):continue
            for r in parse(z,path):
                f=finishes[r['id']];require(f['exit_code']==r['exit_code']);require(f['stdout']==r['stdout']);require(f['process_wall_ns']==r['process_wall_ns']);require(f['os_peak_rss_bytes_at_completion']==r['os_peak_rss_bytes_at_completion'])
                if r['exit_code']==0:require(json.loads(f['stdout'])==r['value'])
        prefix=f'namespace-opt-{host}-comparison';samples=parse(z,prefix+'/samples.json');done=parse(z,prefix+'/complete.json');require(done['status']=='pass' and done['samples']==len(samples)==240)
        summary=json.loads((HERE/(host+'-summary.json')).read_text());require(summary==parse(z,prefix+'/summary.json'))
        rows={v:parse(z,f'namespace-opt-{host}-{v}-benchmark/rows.json') for v in ['n3','n4','n5']};roots[host]={}
        for s in samples:
            r=rows[s['version']][s['row']];require(r['exit_code']==0);require(s['native_ns']==r['value']['native_ns']);require(s['rss']==r['os_peak_rss_bytes_at_completion']>0);require(s['result']==r['value']['result']['result']);require(s['result']['stats']['pending_bytes_peak']<=1<<20)
            require(s['before']==summary['seeds'][f"{s['group']}-{s['count']}"]['inventory']);require(r['config']['generation']==1 and r['config']['head']=='main')
            key=(s['group'],s['count'],s['k'],s['block']);roots[host].setdefault(key,[]).append(s['result']['snapshot'])
        require(len(roots[host])==80 and all(len(v)==3 and len(set(v))==1 for v in roots[host].values()))
        for g in summary['groups']:
            ss=[s for s in samples if (s['version'],s['group'],s['count'],s['k'])==(g['version'],g['group'],g['count'],g['k'])];require(len(ss)==5 and {s['block'] for s in ss}==set(range(5)));rr=[rows[g['version']][s['row']] for s in ss]
            values=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss])
            for name in ss[0]['result']['stats']:values[name]=[s['result']['stats'][name] for s in ss]
            require(g['metrics']=={k:dict(min=min(v),median=statistics.median(v),p95=max(v),max=max(v),values=v) for k,v in values.items()})
        require(len(summary['groups'])==48)
        for v,calls,cases in [('n4',176,51),('n5',178,52)]:
            require(parse(z,f'namespace-opt-{host}-{v}-qualification/complete.json')==dict(status='pass',cases=cases,calls=calls))
        cc=parse(z,prefix+'/checks.json');require(sum(r['check']=='seed-full-audit' for r in cc)==7);require(sum(r['check']=='final-full-audit' for r in cc)==9)
        catalog=parse(z,prefix+'/catalog-audit.json');require(catalog==summary['catalogues']);require(len(catalog)==9)
        for r in catalog:require(r['records']-r['reachable_records']==r['unreachable_records']==sum(r['unreachable_kinds'].values()))
        results[host]=dict(files=len(manifest['files']),native_command_receipts=len(finishes),expected_nonzero=sum(r['exit_code']!=0 for r in finishes.values()),samples=240,qualification_cases=103)
require(roots['windows']==roots['wsl'])
result=dict(status='pass',checks=checks,hosts=results,cross_variant_and_host_roots='equal',scope='archive/source/harness hashes, native command pairing, raw timing/ACK/sample bindings, all aggregate statistics, full-entry/catalogue audit receipts; physical DB audits executed before collection')
(HERE/'audit-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
