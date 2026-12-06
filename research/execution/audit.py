import math,statistics,zipfile
from fixtures import *
checks=0
def check(ok):
    global checks
    assert ok;checks+=1
report={};sources={};paired={}
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive'];check(sha(archive)==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        check(set(z.namelist())==set(manifest['files']))
        for name,meta in manifest['files'].items():
            data=z.read(name);check(len(data)==meta['bytes'] and hashlib.sha256(data).hexdigest()==meta['sha256'])
        def read(name):return json.loads(z.read(name))
        build=read('build-e3/build.json');check(build['status']=='pass');check(build['environment']['RUSTFLAGS']=='-C target-cpu=native')
        sources[host]={name:hashlib.sha256(z.read('build-e3/source/'+name).replace(b'\r\n',b'\n')).hexdigest() for name in build['sources']}
        for name,digest in build['sources'].items():check(hashlib.sha256(z.read('build-e3/source/'+name)).hexdigest()==digest)
        data={};all_oracles=[]
        for suite in ['proof','regression','bench']:
            prefix=f'execution-{host}-{suite}-e3/';summary=read(prefix+'summary.json');check(summary['status']=='pass');rows=read(prefix+'rows.json');check(summary['calls']==len(rows));data[suite]=summary
            provenance=read(prefix+'provenance.json');check(provenance['binary_sha256']==build['binary']['sha256'])
            for name,digest in provenance['sources'].items():check(hashlib.sha256(z.read(prefix+'harness/'+name)).hexdigest()==digest)
            for row in rows:
                check(row['exit_code'] in [0,2,86]);config=row['config'];relative=config['path'].replace('\\','/').split(prefix.rstrip('/')+'/',1)[1];quota=read(prefix+relative+'/quota.json')['quota']
                check(all(v['total']<=quota for v in [row['after'],*row['length_observations']]))
                if row['exit_code']==0:
                    result=row['value']['result'];inv=result.get('inventory',result);check(inv['metadata_bytes']<=quota//4 and inv['charged_bytes']==inv['pack_bytes']+quota//4 and inv['charged_bytes']<=quota)
                    v=result.get('result',{})
                    if config['op']=='execution' and config['action']=='exact':
                        check(v['hit'] and not v['scheduler_entered'] and set(v['sql_access'])=={'cas_records','cas_bindings'})
                        roots=v['roots'];refs=[bytes.fromhex(config['context'])]+[bytes.fromhex(roots[k]) for k in sorted(roots)]
                        payload=canonical(dict(roots=roots));check(ident('exec-target',payload,refs).hex()==v['target']);check(result['pack_read_bytes']==17+len('exec-target')+len(payload)+32*len(refs))
                    if config['op']=='execution' and config['action']=='build' and v.get('published'):
                        events=v['events'];spawn=[e for e in events if e['event']=='spawned'];commit=[e for e in events if e['event']=='committed'];check(v['executed']==len(spawn)==len(commit))
                        done={e['node']:e['ns'] for e in commit};cached={e['node'] for e in events if e['event']=='cached'}
                        for e in spawn:check(all(d in cached or done[d]<e['ns'] for d in e['deps']))
            if suite in ['proof','regression']:
                cases=read(prefix+'cases.json');check(len(cases)==summary['cases']==34)
                if suite=='proof':
                    limitations=[r['case'] for r in cases if 'unavailable' in r['case'] or 'not-representable' in r['case']];check(len(limitations)==(3 if host=='windows' else 0));data['platform_limitations']=limitations
                    check(any(r['case']=='missing-action-definition-fail-closed' for r in cases));all_oracles.extend(r['oracle'] for r in cases if 'oracle' in r)
                    paired[host]=[(r['oracle']['snapshot'],expected(r['oracle'])[0]) for r in cases if r['case']=='source-free-causal-dag']
            else:
                samples=read(prefix+'samples.json');check(summary['samples']==len(samples)==160);by_id={r['id']:r for r in rows};all_oracles+=read(prefix+'oracles.json')
                for group,stat in summary['groups'].items():
                    mode,jobs=group.split('/');selected=[r for r in samples if r['mode']==mode and r['jobs']==int(jobs)];check(len(selected)==stat['n']==(100 if mode=='exact' else 5));check(set(r['block'] for r in selected)==set(range(5)))
                    for r in selected:
                        raw=by_id[r['row_id']];check(r['native_ns']==raw['value']['native_ns'] and r['process_ns']==raw['process_wall_ns'] and r['parent_rss']==raw['os_peak_rss_bytes_at_completion'] and r['sampled_tree_rss']==raw['sampled_tree_peak_rss'])
                    for metric,v in stat['metrics'].items():
                        xs=sorted(r[metric] for r in selected if r[metric] is not None);check(v==dict(median=statistics.median(xs),p95=xs[math.ceil(.95*len(xs))-1],max=max(xs)))
        # Reconstruct each retained context from bytes/plan/runtime; find matching
        # raw build receipts and independently reproduce action/output identities.
        receipts=[json.loads(line) for name in z.namelist() if name.endswith('/commands.jsonl') for line in z.read(name).decode().splitlines()]
        finishes=[r for r in receipts if r.get('kind')=='finish'];check(len({r['id'] for r in finishes})==len(finishes))
        for o in all_oracles:
            rt=ident('runtime',canonical(dict(protocol='builtin/pbe-action-tool/v1',sha256=build['binary']['sha256'])));check(rt.hex()==o['runtime']);check(ident('exec-context',canonical(o['plan']),[bytes.fromhex(o['snapshot']),rt]).hex()==o['context'])
            roots,outputs,keys=expected(o);matches=0
            for row in finishes:
                config=json.loads(row['argv'][1])
                if config.get('op')=='execution' and config.get('action')=='build' and config.get('context')==o['context'] and row['exit_code']==0:
                    v=json.loads(row['stdout'])['result']['result'];check(v['roots']==roots);matches+=1
                    for e in v.get('events',[]):
                        if e['event'] in ['spawned','cached','committed']:check(e['key']==keys[e['node']])
            check(matches>0)
        negative=read(f'execution-{host}-negative-e2/summary.json');check(negative['incorrect_acceptance'] and negative['status']=='negative-control-confirmed')
        data.update(build=build,archive_sha256=manifest['archive_sha256'],all_attempt_ack_receipts=len(finishes),negative_control=negative['status']);report[host]=data
check(sources['windows']==sources['wsl']);check(paired['windows']==paired['wsl'])
save(HERE/'summary.json',dict(status='pass',checks=checks,hosts=report,scope='finite source/action composition; independent IDs/causality/archive/raw timing; Windows capability exclusions explicit; G1/G4/G2/M0 remain open'))
print(json.dumps(dict(status='pass',checks=checks,receipts={h:v['all_attempt_ack_receipts'] for h,v in report.items()})))
