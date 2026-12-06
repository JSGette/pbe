"""Verify shipped archives, complete receipts, statistics and cross-host roots."""
import hashlib,json,zipfile,math,statistics
from collections import defaultdict
from pathlib import Path
HERE=Path(__file__).parent;checks=0
def require(value):
    global checks
    assert value;checks+=1
def parse(z,name):return json.loads(z.read(name))
summary=json.loads((HERE/'summary.json').read_text());archives={};samples_by_host={};results={}
for host in ['windows','wsl']:
    m=json.loads((HERE/'evidence'/f'{host}-manifest.json').read_text());p=HERE/'evidence'/m['archive'];require(p.stat().st_size==m['archive_bytes']);require(hashlib.sha256(p.read_bytes()).hexdigest()==m['archive_sha256']);z=zipfile.ZipFile(p);archives[host]=z;require(set(z.namelist())==set(m['files']))
    for name,r in m['files'].items():
        data=z.read(name);require(len(data)==r['bytes']);require(hashlib.sha256(data).hexdigest()==r['sha256'])
    starts={};finishes={};failed=[]
    for name in z.namelist():
        if not name.endswith('/commands.jsonl'):continue
        for line in z.read(name).splitlines():
            row=json.loads(line)
            if row['kind']=='start':require(row['id'] not in starts);starts[row['id']]=row
            elif row['kind']=='finish':
                require(row['id'] in starts and row['id'] not in finishes);require(row['argv']==starts[row['id']]['argv']);require(row['exit_code'] in [0,2,86]);finishes[row['id']]=row
                if row['exit_code']:failed.append(dict(id=row['id'],exit_code=row['exit_code'],campaign=name.split('/')[0]))
    require(set(starts)==set(finishes))
    for name in z.namelist():
        if name.startswith('build-') and name.endswith('/build.json'):
            build=parse(z,name);root=name.rsplit('/',1)[0]
            for source,sha in build['sources'].items():require(hashlib.sha256(z.read(root+'/source/'+source)).hexdigest()==sha)
            if 'binary' in build:require(build['binary']['sha256']==m['binary_hashes'][root.removeprefix('build-')])
        if name.endswith('/provenance.json'):
            provenance=parse(z,name);root=name.rsplit('/',1)[0]
            for key,sub in [('sources','harness'),('namespace_sources','namespace-harness')]:
                for source,sha in provenance.get(key,{}).items():require(hashlib.sha256(z.read(root+'/'+sub+'/'+source)).hexdigest()==sha)
    grouped=defaultdict(list);samples_by_host[host]=[];native_calls=0
    for campaign,expected in [('benchmark',1441),('matched',50),('isolated',100)]:
        root=f'namespace-{host}-n3-{campaign}';rows=parse(z,root+'/rows.json');samples=parse(z,root+'/samples.json');done=parse(z,root+'/complete.json');require(done['status']=='pass');require(done['samples']==len(samples)==expected);require(done['calls']==len(rows));native_calls+=len(rows)
        for row in rows:
            finish=finishes[row['id']];require(finish['exit_code']==0);require(json.loads(finish['stdout'])==row['value']);require(finish['os_peak_rss_bytes_at_completion']==row['os_peak_rss_bytes_at_completion']);require(finish['process_wall_ns']==row['process_wall_ns'])
        for s in samples:
            r=rows[s['row']];require(s['native_ns']==r['value']['native_ns']);require(s['result']==r['value']['result']['result']);require(s['rss']==r['os_peak_rss_bytes_at_completion'] and s['rss']>0);require(s['result'].get('stats',{}).get('pending_bytes_peak',0)<=1<<20)
            grouped[s['count'],s['group']].append(s);samples_by_host[host].append((s['count'],s['group'],s['block'],s['result'].get('snapshot'),s['result'].get('root'),s['result'].get('value',{}).get('digest')))
    for g in summary['hosts'][host]['groups']:
        rows=grouped[g['count'],g['group']];values=sorted(r['native_ns']/1e6 for r in rows);require(g['native_ms']==dict(n=len(values),min=values[0],median=statistics.median(values),p95=values[math.ceil(.95*len(values))-1],max=values[-1]))
    require(summary['hosts'][host]['samples']==1591 and summary['hosts'][host]['calls']==native_calls)
    retention=parse(z,f'namespace-{host}-n3-isolated/retention.json');require(retention==summary['hosts'][host]['isolated_retention']);require(retention['roots']==100 and retention['edits']==99 and retention['full_stream_audit']['entries']==10000000)
    require(retention['owned_logical_to_live']==sum(f['logical'] for f in retention['files'].values())/retention['unique_reachable_bytes']);require(retention['allocated_files_to_live']==sum(f['allocated'] for f in retention['files'].values())/retention['unique_reachable_bytes'])
    q=parse(z,f'namespace-{host}-n3-qualification/complete.json');require(q==dict(status='pass',cases=42,calls=145))
    require(summary['catalog_audits'][host]==parse(z,f'namespace-{host}-catalog-audit.json'))
    for r in summary['catalog_audits'][host]:require(r['records']>=r['reachable_records']>0 and r['records']-r['reachable_records']==r['unreachable_records'])
    results[host]=dict(files=len(m['files']),native_command_receipts=len(finishes),nonzero_expected_or_retained_failures=len(failed),measured_samples=1591,qualified_cases=42)
require(samples_by_host['windows']==samples_by_host['wsl'])
for z in archives.values():z.close()
result=dict(status='pass',checks=checks,hosts=results,cross_host_namespace_roots='equal',scope='archive hashes, source provenance, command pairing, raw timing/ACK/sample bindings, aggregate nearest-rank statistics, full-entry/catalogue audit receipts; physical DB audits executed before collection')
(HERE/'audit-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
