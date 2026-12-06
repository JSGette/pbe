"""Recompute archive integrity, canonical outcomes and benchmark summaries."""
import math,statistics,zipfile
from common import *
checks=0
def check(ok):
    global checks
    assert ok;checks+=1
report={};oracles={};source_sets={}
for host in ['windows','wsl']:
    manifest=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());archive=HERE/'evidence'/manifest['archive'];check(sha(archive)==manifest['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        check(set(z.namelist())==set(manifest['files']))
        for name,meta in manifest['files'].items():
            data=z.read(name);check(len(data)==meta['bytes'] and hashlib.sha256(data).hexdigest()==meta['sha256'])
        def read(name):return json.loads(z.read(name))
        source_sets[host]={name.split('/source/',1)[1]:hashlib.sha256(z.read(name).replace(b'\r\n',b'\n')).hexdigest() for name in z.namelist() if name.startswith('build-c3/source/')}
        build=read('build-c3/build.json');check(build['status']=='pass');check(build['environment']['RUSTFLAGS']=='-C target-cpu=native')
        for source,digest in build['sources'].items():check(hashlib.sha256(z.read('build-c3/source/'+source)).hexdigest()==digest)
        data={};all_rows=[]
        for suite in ['proof','boundary','bench']:
            prefix=f'composition-{host}-{suite}-c3/';summary=read(prefix+'summary.json');check(summary['status']=='pass');rows=read(prefix+'rows.json');check(summary['calls']==len(rows));all_rows.extend(rows);data[suite]=summary
            provenance=read(prefix+'provenance.json');check(provenance['binary_sha256']==build['binary']['sha256'])
            for name,digest in provenance['sources'].items():check(hashlib.sha256(z.read(prefix+'harness/'+name)).hexdigest()==digest)
            for row in rows:
                check(row['exit_code'] in [0,2,86]);config=row['config'];path=Path(config['path'].replace('\\','/')).name
                policy=read(prefix+path+'/quota.json');quota=policy['quota'];check(all(v['total']<=quota for v in [row['after'],*row['length_observations']]))
                v=row['value'];
                if row['exit_code']==0:
                    check(v['status']=='pass');r=v['result'];inv=r.get('inventory',r)
                    check(inv['metadata_bytes']<=quota//4 and inv['charged_bytes']==inv['pack_bytes']+quota//4 and inv['charged_bytes']<=quota)
                    if config['action']=='exact':
                        exact=r['result'];check(exact['hit'] and not exact['evaluator_entered'] and set(exact['sql_access'])=={'cas_records','cas_bindings'} and r['pack_read_bytes']==63)
                        check(ident('target',exact['value'].to_bytes(8,'little',signed=True),[bytes.fromhex(config['context'])]).hex()==exact['root'])
            if suite=='proof':
                cases=read(prefix+'cases.json');check(summary['cases']==34==len(cases));oracles[host]=[r['oracle'] for r in cases if 'oracle' in r]
            if suite=='bench':
                samples=read(prefix+'samples.json');check(len(samples)==420);by_id={r['id']:r for r in rows}
                for fixture,modes in summary['fixtures'].items():
                    for mode,stat in modes.items():
                        selected=[s for s in samples if s['fixture']==fixture and s['mode']==mode];check(len(selected)==stat['n']==(100 if mode=='exact' else 5));check(set(s['block'] for s in selected)==set(range(5)))
                        for sample in selected:
                            row=by_id[sample['row_id']];check(sample['native_ns']==row['value']['native_ns'] and sample['process_wall_ns']==row['process_wall_ns'] and sample['rss']==row['os_peak_rss_bytes_at_completion'])
                        for metric,values in stat['metrics'].items():
                            xs=sorted(s[metric] for s in selected);check(values==dict(median=statistics.median(xs),p95=xs[math.ceil(.95*len(xs))-1],max=max(xs)))
        # Native receipt count also includes failed development harness attempts.
        receipts=[json.loads(line) for name in z.namelist() if name.endswith('/commands.jsonl') for line in z.read(name).decode().splitlines()]
        finished=[r for r in receipts if r.get('kind')=='finish'];check(len({r['id'] for r in finished})==len(finished))
        data['build']=build;data['archive_sha256']=manifest['archive_sha256'];data['all_attempt_ack_receipts']=len(finished);report[host]=data
check(oracles['windows']==oracles['wsl']);check(source_sets['windows']==source_sets['wsl'])
result=dict(status='pass',checks=checks,hosts=report,scope='finite composition evidence; canonical equality, hook census, file lengths, raw timing recomputation; not device-cold, power-loss, 24h soak, production ByteBudget or full G2/M0')
save(HERE/'summary.json',result);print(json.dumps(dict(status='pass',checks=checks,receipts={h:r['all_attempt_ack_receipts'] for h,r in report.items()})))
