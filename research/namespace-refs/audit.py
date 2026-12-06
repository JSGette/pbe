"""Independent immutable receipt, aggregate and cross-format semantic verifier."""
import argparse,hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0;results={};hostroots={};hostdigests={};sources={}
p=argparse.ArgumentParser();p.add_argument('--host',choices=['windows','wsl']);a=p.parse_args();hosts=[a.host] if a.host else ['windows','wsl']
def require(value):
    global checks
    assert value;checks+=1
def parse(z,path):return json.loads(z.read(path))
for host in hosts:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive']
    require(archive.stat().st_size==manifest['archive_bytes']);require(hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        require(set(z.namelist())==set(manifest['files']));starts={};finishes={};sources[host]={};reader_starts=0;reader_finishes=0
        for path,metadata in manifest['files'].items():
            data=z.read(path);require(len(data)==metadata['bytes']);require(hashlib.sha256(data).hexdigest()==metadata['sha256'])
            if path.endswith('/commands.jsonl'):
                for line in data.splitlines():
                    r=json.loads(line)
                    if r['kind']=='start':require(r['id'] not in starts);starts[r['id']]=r
                    if r['kind']=='finish':
                        require(r['id'] in starts and r['id'] not in finishes);require(r['argv']==starts[r['id']]['argv']);require(r['exit_code'] in [0,2,86]);finishes[r['id']]=r
                    if r['kind']=='reader_start':reader_starts+=1
                    if r['kind']=='reader_finish':reader_finishes+=1;require(r['exit_code']==0)
            if path.startswith('build-') and path.endswith('/build.json'):
                b=json.loads(data);prefix=path.rsplit('/',1)[0];sources[host][prefix]=b['sources']
                for name,digest in b['sources'].items():require(hashlib.sha256(z.read(prefix+'/source/'+name)).hexdigest()==digest)
                require(b['status']=='pass' and b['binary']['sha256']==manifest['binary_hashes'][prefix.removeprefix('build-')]);require(b['environment']['RUSTFLAGS']=='-C target-cpu=native')
                cargo=z.read(prefix+'/source/Cargo.toml');require(all(s in cargo for s in [b'opt-level = 3',b'lto = "fat"',b'codegen-units = 1',b'panic = "abort"',b'incremental = false']))
                require(b['environment']['CFLAGS']==('/O2 /Ob3 /arch:AVX2' if host=='windows' else '-O3 -march=native -mtune=native'))
                if prefix=='build-n9a':require(parse(z,'namespace-refs-source-n9a.json')['sources']==b['sources'])
            if path.endswith('/provenance.json'):
                v=json.loads(data);prefix=path.rsplit('/',1)[0]
                for key,directory in [('sources','harness'),('namespace_sources','namespace-harness'),('refs_sources','refs-harness')]:
                    for name,digest in v.get(key,{}).items():require(hashlib.sha256(z.read(prefix+'/'+directory+'/'+name)).hexdigest()==digest)
        require(starts.keys()==finishes.keys());require(reader_starts==reader_finishes==72)
        require(z.read('support/namespace-layout/layoutmodel.py')==(HERE.parent/'namespace-layout/layoutmodel.py').read_bytes())
        for path in z.namelist():
            if not path.endswith('/rows.json'):continue
            for r in parse(z,path):
                f=finishes[r['id']];require(f['exit_code']==r['exit_code']);require(f['stdout']==r['stdout']);require(f['process_wall_ns']==r['process_wall_ns']);require(f['os_peak_rss_bytes_at_completion']==r['os_peak_rss_bytes_at_completion'])
                if r['exit_code']==0:require(json.loads(f['stdout'])==r['value'])
        prefix=f'namespace-refs-{host}-comparison';samples=parse(z,prefix+'/samples.json');done=parse(z,prefix+'/complete.json');require(done['status']=='pass' and done['samples']==len(samples)==510)
        summary=json.loads((HERE/(host+'-summary.json')).read_text());require(summary==parse(z,prefix+'/summary.json'));require(sum(s['action']=='lookup' for s in samples)==165)
        versions=['n6a','n8b','n9a'];rows={v:parse(z,f'namespace-refs-{host}-{v}-benchmark/rows.json') for v in versions};hostroots[host]={}
        for s in samples:
            r=rows[s['version']][s['row']];require(r['exit_code']==0);require(s['native_ns']==r['value']['native_ns']);require(s['rss']==r['os_peak_rss_bytes_at_completion']>0);require(s['result']==r['value']['result']['result']);require(s['phase_trace']==r['value']['result']['phase_trace']);require(s['result']['stats']['pending_bytes_peak']<=1<<20)
            require(s['before']==summary['seeds'][f"{s['version']}-{s['group']}-{s['count']}"]['inventory']);require(r['config']['action']==s['action'])
            if s['action']=='edit':require(r['config']['generation']==1 and r['config']['head']=='main')
            else:require(s['before']==s['after'])
            key=tuple(s[k] for k in ['action','version','group','count','k']);hostroots[host].setdefault(key,set()).add(json.dumps(s['result'],sort_keys=True))
        require(all(len(v)==1 for v in hostroots[host].values()))
        for g in summary['groups']:
            key=tuple(g[k] for k in ['study','action','version','group','count','k']);ss=[s for s in samples if tuple(s[k] for k in ['study','action','version','group','count','k'])==key];count=30 if g['study']=='tail' else 5
            require(len(ss)==count and {s['block'] for s in ss}==set(range(count)));rr=[rows[g['version']][s['row']] for s in ss]
            vals=dict(native_ms=[s['native_ns']/1e6 for s in ss],rss_mib=[s['rss']/(1<<20) for s in ss],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in ss],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in ss],file_growth=[s['after']['total']-s['before']['total'] for s in ss],ref_page_reads=[s['result']['stats'].get('ref_page_reads',0) for s in ss])
            for name in ss[0]['result']['stats']:vals[name]=[s['result']['stats'][name] for s in ss]
            for phase in ss[0]['phase_trace']:vals['phase_'+phase+'_ms']=[s['phase_trace'][phase]['ns']/1e6 for s in ss]
            require(g['metrics']=={k:dict(min=min(v),median=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v),values=v) for k,v in vals.items()})
        require(len(summary['groups'])==87)
        probes=parse(z,prefix+'/format-probe.json');require(probes==summary['format_probe'] and probes['status']=='pass' and len(probes['checks'])==6)
        require(all(r['reader']!=r['writer'] and r['exit_code']==2 and r['error']=='invalid namespace snapshot' for r in probes['checks']))
        for v,cases,calls in [('n6a',72,267),('n8b',75,276),('n9a',85,306)]:
            pq=f'namespace-refs-{host}-{v}-qualification';require(parse(z,pq+'/complete.json')==dict(status='pass',cases=cases,calls=calls));qq=parse(z,pq+'/qualification.json');require(len(qq)==cases and all(q['status']=='pass' for q in qq))
            require(sum(q['case']=='indirect-crash-publication' for q in qq)==6);require(any(q['case']=='indirect-source-action-and-old-AC' for q in qq));require(any(q['case']=='indirect-to-direct-live-old-root-gc-relocation' for q in qq))
            if v=='n9a':require(sum(q['case']=='reference-page-corruption-rejected' for q in qq)==10)
        cc=parse(z,prefix+'/checks.json');require(cc==summary['checks']);require(sum(c['check']=='seed-full-audit' for c in cc)==33);require(sum(c['check']=='final-full-audit' for c in cc)==33);hostdigests[host]={}
        for c in cc:
            if 'semantic_digest' not in c:continue
            key=tuple(c[k] for k in ['check','group','count','k']);hostdigests[host].setdefault(key,set()).add(c['semantic_digest'])
            if c['version']=='n9a' and c['group']=='ladder-unique' and c['count']==1024:require(c['entries']==2046 and c['pages']==1 and c['ref_pages']==16)
        require(all(len(v)==1 for v in hostdigests[host].values()))
        results[host]=dict(files=len(manifest['files']),native_command_receipts=len(finishes),held_readers=reader_finishes,nonzero_receipts=sum(r['exit_code']!=0 for r in finishes.values()),samples=510,qualification_cases=232,full_tree_audits=66)
if not a.host:require(hostroots['windows']==hostroots['wsl']);require(hostdigests['windows']==hostdigests['wsl']);require(sources['windows']==sources['wsl'])
result=dict(status='pass',checks=checks,hosts=results,cross_host_same_format_roots_and_counters='not-run' if a.host else 'equal',cross_format_semantic_digests='equal',cross_host_source_bytes='not-run' if a.host else 'equal',scope='source/harness/archive hashes, native receipts, all sample bindings and aggregates, qualification, full-entry audit receipts and format rejection; no full M0 gate claim')
(HERE/((a.host+'-' if a.host else '')+'audit-result.json')).write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
