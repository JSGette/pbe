import hashlib, json, math, statistics, zipfile, tomllib
from pathlib import Path
from model import model_snapshot, apply_model
HERE=Path(__file__).parent
checks=0
def check(condition,detail):
    global checks
    assert condition,detail
    checks+=1
def digest(data):return hashlib.sha256(data).hexdigest()
hosts={};archives={};source_sets={}
for host in ['windows','wsl']:
    manifest=json.loads((HERE/f'evidence/{host}-manifest.json').read_text(encoding='utf-8'));path=HERE/'evidence'/manifest['archive']
    check(path.stat().st_size==manifest['archive_bytes'] and digest(path.read_bytes())==manifest['archive_sha256'],host+' archive')
    with zipfile.ZipFile(path) as z:
        check(set(z.namelist())==set(manifest['files']),host+' entries')
        for name,value in manifest['files'].items():
            data=z.read(name);check(len(data)==value['bytes'] and digest(data)==value['sha256'],name)
        def read(name):return json.loads(z.read(name))
        builds={v:read(f'build-{v}/build.json') for v in ['s1','s2','s3']}
        for version,build in builds.items():
            check(manifest['binary_hashes'][version]==build['binary']['sha256'],version+' post-run binary readback')
            check(build['status']=='pass' and all(v['exit_code']==0 for v in build['commands']),version+' build')
            for name,sha in build['sources'].items():check(digest(z.read(f'build-{version}/source/{name}'))==sha,name+' source')
            source=read('capture-source-'+version+'.json')
            check(source['sources']==build['sources'],version+' immutable source copy')
            check(build['environment']['RUSTFLAGS']=='-C target-cpu=native',version+' flags')
            cargo=tomllib.loads(z.read(f'build-{version}/source/Cargo.toml').decode())['profile']['perf']
            check(cargo['opt-level']==3 and cargo['lto']=='fat' and cargo['codegen-units']==1,version+' perf profile')
        source_sets[host]={name:z.read('build-s3/source/'+name).replace(b'\r\n',b'\n') for name in builds['s3']['sources']}
        for name in ['forest.rs','edits.rs','indexed_put.rs']:
            check(source_sets[host]['src/'+name]==(HERE/name).read_bytes().replace(b'\r\n',b'\n'),name+' delivered source')
        for name in [n for n in z.namelist() if n.endswith('/provenance.json')]:
            provenance=read(name);prefix=name.rsplit('/',1)[0]
            check(provenance['binary_sha256']==builds[provenance['version']]['binary']['sha256'],name+' binary')
            for filename,sha in provenance['sources'].items():check(digest(z.read(prefix+'/harness/'+filename))==sha,name+' '+filename)
        for name in [n for n in z.namelist() if '/harness/' not in n and n.endswith('/commands.jsonl')]:
            for event in map(json.loads,z.read(name).decode().splitlines()):
                if event['kind']=='control_file':
                    filename=event['path'].replace('\\','/').split('/')[-1]
                    check(digest(z.read(name.rsplit('/',1)[0]+'/'+filename))==event['sha256'],'control hash')
        prefix=f'capture-{host}-'
        proof=read(prefix+'proof-s3/summary.json');check(proof['status']=='pass' and proof['cases']==33,'source proof')
        for version in ['s2','s3']:
            check(len(read(prefix+'proof-'+version+'/cases.json'))==33,'source cases')
            for study,count in [('actions',34),('numeric',34),('bounds',2)]:
                value=read(prefix+study+'-'+version+'/summary.json');check(value['status']=='pass' and value['cases']==count,study)
        check(read(prefix+'negative-s1/summary.json')['status']=='negative-control-confirmed','depth negative')
        check(read(prefix+'fixed-s3/summary.json')['status']=='pass','depth fixed')
        mixed=read(prefix+'proof-s3/mixed-live-negative.json')
        check(mixed['status']=='limitation-confirmed' and ['0','0'] not in mixed['states'],'mixed states')
        check(mixed['accepted']['result']['result']['snapshot']==model_snapshot(mixed['impossible_atomic_model']),'mixed canonical root')
        check([(e['pass'],e['name']) for e in mixed['events']]==[(1,'a'),(1,'b'),(2,'a'),(2,'b')],'mixed hook sequence')
        for version in ['s2','s3']:
            for oracle in read(prefix+'proof-'+version+'/oracles.json'):check(model_snapshot(oracle['model'])==oracle['snapshot'],'edit oracle')
        receipt_count=0
        for name in [n for n in z.namelist() if n.endswith('/rows.json') and '/harness/' not in n]:
            for row in read(name):
                receipt_count+=1
                check(row['exit_code'] in [0,2,86],'native code')
                for obs in [row['after'],*row['length_observations']]:check(sum(obs['files'].values())==obs['total'],'file inventory')
                value=row.get('value') or {}
                if value.get('status')!='pass':continue
                result=value.get('result',{});inventory=result.get('inventory')
                if inventory:
                    check(sum(inventory['files'].values())==inventory['owned_file_bytes'],'native inventory')
                    check(inventory['owned_file_bytes']<=inventory['quota'],'quota files')
                result=result.get('result',{})
                if 'batch' in result:
                    b=result['batch'];check(b['peak_records']<=row['config'].get('batch_records',64) and b['peak_encoded_bytes']<=256<<10,'batch bounds')
                    check(b['publish_ns']<=result['first_scan_including_publish_ns'],'phase timing')
                if 'stats' in result:
                    s=result['stats'];check(s['staged_records']<=512 and s['staged_encoded_bytes']<=1<<20 and s['changed_bytes']<=65536,'edit bounds')
                    check(result['workspace_reads']==0 and result['publish_calls']==1,'edit no workspace path, single commit')
        rows={r['id']:r for r in read(prefix+'bench-s2/rows.json')};samples=read(prefix+'bench-s2/samples.json');bench=read(prefix+'bench-s2/summary.json')
        check(bench['status']=='pass' and len(samples)==bench['samples']==495 and bench['calls']==len(rows)==615,'bench completeness')
        for s in samples:
            r=rows[s['row_id']];check(s['native_ns']==r['value']['native_ns'] and s['process_ns']==r['process_wall_ns'],'timing receipt')
            check(s['parent_rss']==r['os_peak_rss_bytes_at_completion'] and s['sampled_tree_rss']==r['sampled_tree_peak_rss'],'RSS receipt')
            check(s['result']==r['value']['result']['result'],'native counters')
            if s['mode'].startswith('edit'):
                check(s['result']['stats']['visited_directories']==(2 if s['mode']=='edit-one' else 32),'path visits')
        for key,group in bench['groups'].items():
            mode,count,batch=key.split('/');subset=[s for s in samples if (s['mode'],s['count'],s['batch'])==(mode,int(count),int(batch))]
            check(len(subset)==group['n'],'group n')
            for metric,expected in group['metrics'].items():
                xs=sorted(s[metric] for s in subset if s[metric] is not None);check(expected==dict(observed=len(xs),missing=len(subset)-len(xs),median=statistics.median(xs) if xs else None,p95=xs[math.ceil(.95*len(xs))-1] if xs else None,max=max(xs) if xs else None),'quantiles')
        for o in read(prefix+'bench-s2/oracles.json'):
            m=o['initial']['model'];check(model_snapshot(m)==o['initial']['snapshot'],'initial root')
            for step in o['edits']:
                m=apply_model(m,step['ops']);check(model_snapshot(m)==step['snapshot'],'sequential edit root')
            check(model_snapshot(m)==o['final_snapshot'],'final root')
        phases={}
        for batch in [1,16,64,256]:
            selected=[s['result'] for s in samples if s['mode']=='import-fresh' and s['count']==1024 and s['batch']==batch]
            phases[str(batch)]={k:statistics.median(x[k] for x in selected) for k in ['first_scan_including_publish_ns','verification_ns','snapshot_publish_ns']}
            phases[str(batch)].update({k:statistics.median(x['batch'][k] for x in selected) for k in ['publish_calls','publish_ns','peak_records','peak_encoded_bytes']})
        paired=read(prefix+'paired-s3/summary.json');paired_samples=read(prefix+'paired-s3/samples.json');paired_rows={r['id']:r for r in read(prefix+'paired-s3/rows.json')}
        check(paired['status']=='pass' and paired['samples']==len(paired_samples)==240 and paired['calls']==len(paired_rows)==320,'paired completeness')
        for sample in paired_samples:
            r=paired_rows[sample['row_id']];check(sample['record_id_calls']==r['value']['record_id_calls'],'ID call count')
            check(r['config']['reference_put']==sample['mode'].startswith('reference-'),'paired selection')
            check(sample['native_ns']==r['value']['native_ns'] and sample['process_ns']==r['process_wall_ns'],'paired timing receipt')
            check(sample['parent_rss']==r['os_peak_rss_bytes_at_completion'] and sample['sampled_tree_rss']==r['sampled_tree_peak_rss'],'paired memory receipt')
        for key,group in paired['groups'].items():
            mode,count,batch=key.split('/');subset=[s for s in paired_samples if (s['mode'],s['count'],s['batch'])==(mode,int(count),int(batch))];check(len(subset)==group['n'],'paired group')
            for metric,expected in group['metrics'].items():
                xs=sorted(s[metric] for s in subset if s[metric] is not None);check(expected==dict(observed=len(xs),missing=len(subset)-len(xs),median=statistics.median(xs) if xs else None,p95=xs[math.ceil(.95*len(xs))-1] if xs else None,max=max(xs) if xs else None),'paired quantiles')
        for o in read(prefix+'paired-s3/oracles.json'):
            m=o['initial']['model'];check(model_snapshot(m)==o['initial']['snapshot'],'paired initial root')
            for step in o['edits']:
                m=apply_model(m,step['ops']);check(model_snapshot(m)==step['snapshot'],'paired edit root')
            check(model_snapshot(m)==o['final_snapshot'],'paired final root')
        pair_gains={}
        for count in [16,1024]:
            for mode,batch in [('import',64),('import',256),('edit-one',1),('edit-sixteen',16)]:
                ref=paired['groups'][f'reference-{mode}/{count}/{batch}'];opt=paired['groups'][f'indexed-{mode}/{count}/{batch}']
                pair_gains[f'{mode}/{count}/{batch}']=dict(native_median_ratio=ref['metrics']['native_ns']['median']/opt['metrics']['native_ns']['median'],reference_id_calls=ref['metrics']['record_id_calls']['median'],indexed_id_calls=opt['metrics']['record_id_calls']['median'])
        hosts[host]=dict(proof=proof,actions=read(prefix+'actions-s3/summary.json'),numeric=read(prefix+'numeric-s3/summary.json'),bounds=read(prefix+'bounds-s3/summary.json'),bench=bench,paired=paired,pair_gains=pair_gains,phase_1024=phases,receipt_count=receipt_count,binary=builds['s3']['binary']['sha256'])
        archives[host]={k:v for k,v in manifest.items() if k!='files'}
check(source_sets['windows']==source_sets['wsl'],'cross-host source parity')
output=dict(status='pass',checks=checks,hosts=hosts,archives=archives,scope='finite source study; mixed live capture explicitly non-atomic; no G1/M0 pass')
(HERE/'summary.json').write_text(json.dumps(output,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(dict(status='pass',checks=checks,receipts={h:v['receipt_count'] for h,v in hosts.items()})))
