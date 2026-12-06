"""Offline receipt/hash/aggregate verification; physical audits precede collection."""
import hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0;results={};hostroots={};hostdigests={}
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
                if 'binary' in b:require(b['binary']['sha256']==manifest['binary_hashes'][prefix.removeprefix('build-')])
            if path.endswith('/provenance.json'):
                p=json.loads(data);prefix=path.rsplit('/',1)[0]
                for key,directory in [('sources','harness'),('namespace_sources','namespace-harness'),('layout_sources','layout-harness')]:
                    for name,digest in p.get(key,{}).items():require(hashlib.sha256(z.read(prefix+'/'+directory+'/'+name)).hexdigest()==digest)
        require(starts.keys()==finishes.keys())
        require(b'const LEAF:usize=2048;' in z.read('build-n8b/source/src/namespace.rs'))
        cap=parse(z,'namespace-layout-source-n8b.json')['leaf_cap'];require(cap in [128,2048])
        if cap==128:require(json.loads((HERE/'PROVENANCE-CORRECTION.json').read_text())['correct']==2048)
        for path in z.namelist():
            if not path.endswith('/rows.json'):continue
            for r in parse(z,path):
                f=finishes[r['id']];require(f['exit_code']==r['exit_code']);require(f['stdout']==r['stdout']);require(f['process_wall_ns']==r['process_wall_ns']);require(f['os_peak_rss_bytes_at_completion']==r['os_peak_rss_bytes_at_completion'])
                if r['exit_code']==0:require(json.loads(f['stdout'])==r['value'])
        prefix=f'namespace-layout-{host}-comparison';samples=parse(z,prefix+'/samples.json');done=parse(z,prefix+'/complete.json');require(done['status']=='pass' and done['samples']==len(samples)==240)
        summary=json.loads((HERE/(host+'-summary.json')).read_text());require(summary==parse(z,prefix+'/summary.json'))
        rows={v:parse(z,f'namespace-layout-{host}-{v}-benchmark/rows.json') for v in ['n5','n6a','n7a','n8b']};hostroots[host]={};tails={}
        for s in samples:
            r=rows[s['version']][s['row']];require(r['exit_code']==0);require(s['native_ns']==r['value']['native_ns']);require(s['rss']==r['os_peak_rss_bytes_at_completion']>0);require(s['result']==r['value']['result']['result']);require(s['phase_trace']==r['value']['result'].get('phase_trace'));require(s['result']['stats']['pending_bytes_peak']<=1<<20)
            sv='n6a' if s['version']=='n5' else s['version'];require(s['before']==summary['seeds'][f"{sv}-{s['group']}-{s['count']}"]['inventory']);require(r['config']['generation']==1 and r['config']['head']=='main')
            key=(s['study'],s['version'],s['group'],s['count'],s['k']);hostroots[host].setdefault(key,set()).add(s['result']['snapshot'])
            if s['study']=='tail':tails.setdefault(s['block'],[]).append(s['result'])
        require(all(len(v)==1 for v in hostroots[host].values()));require(len(tails)==30 and all(len(v)==2 and v[0]==v[1] for v in tails.values()))
        for g in summary['groups']:
            key=tuple(g[k] for k in ['study','version','group','count','k']);ss=[s for s in samples if tuple(s[k] for k in ['study','version','group','count','k'])==key];count=30 if g['study']=='tail' else 5
            require(len(ss)==count and {s['block'] for s in ss}==set(range(count)));rr=[rows[g['version']][s['row']] for s in ss]
            vals=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss])
            for name in ss[0]['result']['stats']:vals[name]=[s['result']['stats'][name] for s in ss]
            if ss[0]['phase_trace']:
                for phase in ss[0]['phase_trace']:vals['phase_'+phase+'_ms']=[s['phase_trace'][phase]['ns']/1e6 for s in ss]
            require(g['metrics']=={k:dict(min=min(v),median=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v),values=v) for k,v in vals.items()})
        require(len(summary['groups'])==38)
        incompatible=parse(z,prefix+'/format-probe.json');require(incompatible['status']=='pass' and len(incompatible['checks'])==6)
        require(all(r['reader']!=r['writer'] and r['exit_code']==2 and r['error']=='invalid namespace snapshot' for r in incompatible['checks']))
        for v,calls,cases in [('n6a',187,56),('n7a',196,59),('n8b',196,59)]:require(parse(z,f'namespace-layout-{host}-{v}-qualification-v2/complete.json')==dict(status='pass',cases=cases,calls=calls))
        cc=parse(z,prefix+'/checks.json');require(cc==summary['checks']);require(sum(r['check']=='seed-full-audit' for r in cc)==27);require(sum(r['check']=='final-full-audit' for r in cc)==36)
        hostdigests[host]={}
        for r in cc:
            if 'semantic_digest' not in r:continue
            key=tuple(r[k] for k in ['check','group','count','k']);hostdigests[host].setdefault(key,set()).add(r['semantic_digest'])
        require(all(len(v)==1 for v in hostdigests[host].values()))
        results[host]=dict(files=len(manifest['files']),native_command_receipts=len(finishes),nonzero_receipts=sum(r['exit_code']!=0 for r in finishes.values()),samples=240,qualification_cases=174,full_tree_audits=63)
require(hostroots['windows']==hostroots['wsl']);require(hostdigests['windows']==hostdigests['wsl'])
result=dict(status='pass',checks=checks,hosts=results,cross_host_same_format_roots='equal',cross_format_semantic_digests='equal',scope='archive/source/harness hashes, native receipts, sample bindings, all aggregates, qualification and physical full-entry audit receipts; no production gate claim')
(HERE/'audit-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
