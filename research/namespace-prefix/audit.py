"""Independent receipt/aggregate/cross-host verifier; no performance-gate waiver."""
import hashlib,json,math,statistics,zipfile
from pathlib import Path
HERE=Path(__file__).parent;checks=0;hostresults={};hostroots={};hostdigests={};sources={};validators={}
def require(value):
    global checks
    assert value;checks+=1
def parse(z,path):return json.loads(z.read(path))
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive'];require(archive.stat().st_size==manifest['archive_bytes']);require(hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        require(set(z.namelist())==set(manifest['files']));starts={};finishes={};sources[host]={};readers=0;finished_readers=0
        for path,metadata in manifest['files'].items():
            data=z.read(path);require(len(data)==metadata['bytes']);require(hashlib.sha256(data).hexdigest()==metadata['sha256'])
            if path.endswith('/commands.jsonl'):
                campaign=parse(z,path.rsplit('/',1)[0]+'/provenance.json');expected_binary=parse(z,'build-'+campaign['version']+'/build.json')['binary']['path']
                for line in data.splitlines():
                    r=json.loads(line)
                    if r['kind']=='start':require(r['id'] not in starts);require(r['argv'][0]==expected_binary);starts[r['id']]=r
                    if r['kind']=='finish':require(r['id'] in starts and r['id'] not in finishes);require(r['argv']==starts[r['id']]['argv'] and r['exit_code'] in [0,2,86]);finishes[r['id']]=r
                    if r['kind']=='reader_start':readers+=1
                    if r['kind']=='reader_finish':finished_readers+=1;require(r['exit_code']==0)
            if path.startswith('build-') and path.endswith('/build.json'):
                b=json.loads(data);prefix=path.split('/')[0];sources[host][prefix]=b['sources']
                for name,digest in b['sources'].items():require(hashlib.sha256(z.read(prefix+'/source/'+name)).hexdigest()==digest)
                require(b['status']=='pass' and b['binary']['sha256']==manifest['binary_hashes'][prefix.removeprefix('build-')]);require(b['environment']['RUSTFLAGS']=='-C target-cpu=native');cargo=z.read(prefix+'/source/Cargo.toml');require(all(s in cargo for s in [b'opt-level = 3',b'lto = "fat"',b'codegen-units = 1',b'panic = "abort"',b'incremental = false']))
                require(b['environment']['CFLAGS']==('/O2 /Ob3 /arch:AVX2' if host=='windows' else '-O3 -march=native -mtune=native'))
                if prefix.startswith('build-n11'):require(parse(z,'namespace-prefix-source-'+prefix.removeprefix('build-')+'.json')['sources']==b['sources'])
            if path.endswith('/provenance.json'):
                v=json.loads(data);prefix=path.rsplit('/',1)[0]
                require(v['host']==host and v['binary_sha256']==manifest['binary_hashes'][v['version']])
                for key,directory in [('sources','harness'),('namespace_sources','namespace-harness'),('refs_sources','refs-harness'),('decode_sources','decode-harness'),('prefix_sources','prefix-harness')]:
                    for name,digest in v.get(key,{}).items():require(hashlib.sha256(z.read(prefix+'/'+directory+'/'+name)).hexdigest()==digest)
            if path.startswith('support/'):
                require(data==(HERE.parent/path.removeprefix('support/')).read_bytes())
        require(starts.keys()==finishes.keys());require(readers==finished_readers==96)
        require(all(s.keys()==sources[host]['build-n10a'].keys() for s in sources[host].values()))
        def diff(a,b):return {k for k in sources[host][a] if sources[host][a][k]!=sources[host][b][k]}
        require(diff('build-n10a','build-n10p')=={'src/namespace.rs','src/phase_trace.rs'});require(diff('build-n10a','build-n11a')=={'src/namespace.rs'});require(diff('build-n10p','build-n11p')=={'src/namespace.rs'});require(sources[host]['build-n11a']['src/source_validation.rs']==sources[host]['build-n11p']['src/source_validation.rs'])
        for path in z.namelist():
            if path.endswith('/rows.json'):
                for r in parse(z,path):
                    f=finishes[r['id']];require(f['exit_code']==r['exit_code'] and f['stdout']==r['stdout']);require(f['process_wall_ns']==r['process_wall_ns'] and f['os_peak_rss_bytes_at_completion']==r['os_peak_rss_bytes_at_completion'])
                    if r['exit_code']==0:require(json.loads(f['stdout'])==r['value'])
        for v in ['n10a','n10p','n11a','n11p']:
            prefix=f"{'namespace-decode' if v.startswith('n10') else 'namespace-prefix'}-{host}-{v}-qualification";require(parse(z,prefix+'/complete.json')==dict(status='pass',cases=85,calls=306));q=parse(z,prefix+'/qualification.json');require(len(q)==85 and all(x['status']=='pass' for x in q));require(sum(x['case']=='reference-page-corruption-rejected' for x in q)==10);require(sum(x['case']=='indirect-crash-publication' for x in q)==6)
        prefix=f'namespace-prefix-{host}-validator';validator=parse(z,prefix+'/complete.json');commands=parse(z,prefix+'/commands.json');require(len(commands)==3 and all(c['exit_code']==0 for c in commands));require(json.loads(commands[-1]['stdout'])==validator['result']);require(validator['result']==dict(status='pass',cases=227073,accepted=145103,old_component_calls=455607,new_component_calls=406616,ladder_cases=2046,ladder_old_calls=1048575,ladder_new_calls=3069));require(validator['old_sha256']==sources[host]['build-n10a']['src/namespace.rs'] and validator['new_sha256']==sources[host]['build-n11a']['src/namespace.rs']);require(hashlib.sha256(z.read(prefix+'/probe.rs')).hexdigest()==validator['probe_sha256']);require(all(x in validator['flags'] for x in ['opt-level=3','lto=fat','codegen-units=1','panic=abort','target-cpu=native']));validators[host]={k:validator[k] for k in ['result','old_sha256','new_sha256','probe_sha256']}
        require(validator['name_sha256']==sources[host]['build-n10a']['src/source_validation.rs'])
        old_native=z.read('build-n10a/source/src/namespace.rs').decode()
        new_native=z.read('build-n11a/source/src/namespace.rs').decode()
        old_function='pub fn path_valid('+old_native.split('pub fn path_valid(',1)[1].split('fn symbols(',1)[0]
        helper='// Private per-leaf state.'+new_native.split('// Private per-leaf state.',1)[1].split('fn symbols(',1)[0]
        require(helper.strip()==(HERE/'path_prefix.rs').read_text().strip())
        helper=helper.replace('struct PathPrefixValidator','pub struct PathPrefixValidator').replace(' fn validate(',' pub fn validate(')
        template=z.read(f'namespace-prefix-{host}-n11a-qualification/prefix-harness/validator_probe.rs').decode()
        names=z.read('build-n10a/source/src/source_validation.rs').decode().split('fn components(',1)[0]
        expected_probe=template.replace('NAME_FUNCTION',names).replace('OLD_FUNCTION',old_function).replace('NEW_FUNCTION',helper)
        require(z.read(prefix+'/probe.rs')==expected_probe.encode())
        corruption=parse(z,f'namespace-prefix-{host}-corruption/results.json')
        require(parse(z,f'namespace-prefix-{host}-corruption/complete.json')==dict(status='pass',cases=80,accepted=24))
        require(len(corruption)==80 and all(x['status']=='pass' for x in corruption))
        decisions={}
        for case in corruption:
            v=case['version'];directory=f'namespace-prefix-{host}-{v}-corruption'
            row=parse(z,directory+'/rows.json')[case['row']]
            require(row['config']['action']=='lookup' and row['exit_code']==(0 if case['expected_accept'] else 2))
            require(parse(z,directory+'/complete.json')==dict(status='pass',cases=20,calls=40))
            error=None if case['expected_accept'] else row['value']['error']
            if not case['expected_accept']:require(error==({'depth1025':'path bound','bytes4097':'Corrupt: front-code bound'}.get(case['case'],'invalid path component')))
            decisions.setdefault(case['case'],set()).add((case['expected_accept'],case['root'],error))
        require(len(decisions)==20 and all(len(v)==1 for v in decisions.values()))
        hostroots[host]={};hostdigests[host]={}
        for stage in ['final']:
            prefix=f'namespace-prefix-{host}-{stage}-comparison';ss=parse(z,prefix+'/samples.json');done=parse(z,prefix+'/complete.json');summary=json.loads((HERE/f'{host}-{stage}-summary.json').read_text());require(summary==parse(z,prefix+'/summary.json'));require(done['status']=='pass' and done['samples']==len(ss)==(20 if stage=='pilot' else 320));versions=['n10a','n10p'] if stage=='pilot' else ['n10a','n10p','n11a','n11p'];rows={v:parse(z,f'namespace-prefix-{host}-{v}-{stage}-benchmark/rows.json') for v in versions}
            for s in ss:
                r=rows[s['version']][s['row']];require(r['exit_code']==0 and s['native_ns']==r['value']['native_ns']);require(s['rss']==r['os_peak_rss_bytes_at_completion']>0);require(s['result']==r['value']['result']['result'] and s['phase_trace']==r['value']['result']['phase_trace']);require(r['config']['action']==s['action']);require(s['before']==summary['seeds'][f"n10a-{s['group']}-{s['count']}"]['inventory']);require(s['result']['stats']['pending_bytes_peak']<=1<<20)
                if s['action']=='lookup':require(s['before']==s['after'])
                else:require(r['config']['generation']==1 and r['config']['head']=='main')
                key=tuple(s[k] for k in ['action','group','count','k']);hostroots[host].setdefault(key,set()).add(json.dumps(s['result'],sort_keys=True))
                if s['version'].endswith('p'):
                    t=s['phase_trace'];require(t['decode_total']['ns']>=sum(t[k]['ns'] for k in ['decode_refs','decode_entries','decode_canonical']));require(t['leaf_total']['ns']>=t['leaf_refs']['ns']+t['leaf_entries']['ns'])
            diagnostics=parse(z,prefix+'/tail-diagnostics.json')
            require(diagnostics==json.loads((HERE/f'{host}-tail-diagnostics.json').read_text()))
            require(diagnostics['post_hoc'] and diagnostics['acceptance_set_unchanged'])
            require(diagnostics['observations']==[{k:s[k] for k in ['block','action','version','native_ns','cpu_ns','phase_trace']} for s in ss if s['study']=='tail'])
            require(sum(s['action']=='lookup' for s in ss)==(10 if stage=='pilot' else 140));require(len(summary['groups'])==(4 if stage=='pilot' else 44))
            for g in summary['groups']:
                key=tuple(g[k] for k in ['study','action','version','group','count','k']);selected=[s for s in ss if tuple(s[k] for k in ['study','action','version','group','count','k'])==key];n=30 if g['study']=='tail' else 5;require(len(selected)==n and {s['block'] for s in selected}==set(range(n)));rr=[rows[g['version']][s['row']] for s in selected]
                vals=dict(native_ms=[s['native_ns']/1e6 for s in selected],rss_mib=[s['rss']/2**20 for s in selected],process_wall_ms=[r['process_wall_ns']/1e6 for r in rr],process_cpu_ms=[r['os_process_cpu_ns']/1e6 for r in rr],rust_peak_bytes=[r['value']['allocation']['rust_peak_bytes'] for r in rr],rust_total_allocated=[r['value']['allocation']['rust_total_allocated'] for r in rr],pack_read_bytes=[r['value']['result']['pack_read_bytes'] for r in rr],record_id_calls=[r['value']['record_id_calls'] for r in rr],record_growth=[s['after']['records']-s['before']['records'] for s in selected],pack_growth=[s['after']['pack_bytes']-s['before']['pack_bytes'] for s in selected],file_growth=[s['after']['total']-s['before']['total'] for s in selected],ref_page_reads=[s['result']['stats']['ref_page_reads'] for s in selected])
                for k in selected[0]['result']['stats']:vals[k]=[s['result']['stats'][k] for s in selected]
                for k in selected[0]['phase_trace']:vals['phase_'+k+'_ms']=[s['phase_trace'][k]['ns']/1e6 for s in selected]
                require(g['metrics']=={k:dict(min=min(v),median=statistics.median(v),p95=sorted(v)[math.ceil(.95*len(v))-1],max=max(v),values=v) for k,v in vals.items()})
            if stage=='pilot':
                selected=[s for s in ss if s['version']=='n10p' and s['action']=='lookup'];pv=statistics.median(s['phase_trace']['path_validation']['ns'] for s in selected);cv=statistics.median(s['phase_trace']['decode_canonical']['ns'] for s in selected);nv=statistics.median(s['native_ns'] for s in selected);require(summary['candidate_gate']==dict(path_over_canonical=pv/cv,path_over_native=pv/nv,proceed=pv/cv>=.5 and pv/nv>=.3));require(summary['candidate_gate']['proceed'])
            cc=parse(z,prefix+'/checks.json');require(cc==summary['checks']);require(sum(c['check']=='seed-full-audit' for c in cc)==(1 if stage=='pilot' else 4));require(sum(c['check']=='final-full-audit' for c in cc)==(0 if stage=='pilot' else 16))
            for c in cc:
                if 'semantic_digest' in c:
                    key=tuple(c[k] for k in ['check','group','count','k']);hostdigests[host].setdefault(key,set()).add(c['semantic_digest'])
            require(all(len(x)==1 for x in hostroots[host].values()));require(all(len(x)==1 for x in hostdigests[host].values()))
        hostresults[host]=dict(files=len(manifest['files']),native_command_receipts=len(finishes),held_readers=finished_readers,pilot_samples=0,final_samples=320,new_qualification_cases=170,reused_qualification_cases=170,decoder_cases=80,full_tree_audits=20,validator_cases=validator['result']['cases'])
require(sources['windows']==sources['wsl']);require(hostroots['windows']==hostroots['wsl']);require(hostdigests['windows']==hostdigests['wsl']);require(validators['windows']==validators['wsl'])
result=dict(status='pass',checks=checks,hosts=hostresults,cross_host_source_roots_counters_semantics='equal',scope='Immutable sources, exact source-change boundary, differential validator, qualification, receipts, sample bindings, all aggregates and full-tree audit receipts; no full M0 claim')
(HERE/'audit-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
