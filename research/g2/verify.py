"""Read-only receipt audit and nearest-rank statistics; no benchmark rerun."""
import argparse, hashlib, json, math, statistics
from pathlib import Path


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def quantiles(values):
    values = sorted(values)
    return {'n': len(values), 'p50': statistics.median(values),
            'p95': values[math.ceil(.95 * len(values))-1],
            'p99': values[math.ceil(.99 * len(values))-1], 'max': values[-1]}


def audit(folder):
    d = json.loads((folder / 'result.json').read_text(encoding='utf-8')); checks = 0
    def require(value):
        nonlocal checks
        assert value
        checks += 1
    require(d['status'] == 'pass')
    build_path = folder / 'frozen-build/build.json'
    require(sha(build_path) == d['build_receipt_sha256'])
    build = json.loads(build_path.read_text(encoding='utf-8'))
    require(build['normal']['worker']['sha256'] == d['binary_sha256'])
    require(build['status'] == 'pass')
    for location, digest in build['sources'].items():
        require(sha(folder / 'frozen-build/sources' / digest / Path(location).name) == digest)
    for location, digest in d['sources'].items():
        require(sha(folder / 'sources' / digest / Path(location).name) == digest)
    records = [json.loads(x) for x in (folder / 'native/commands.jsonl').read_text(encoding='utf-8').splitlines()]
    starts = {x['id']: x for x in records if x['kind'] == 'start'}
    finished = {x['id']: x for x in records if x['kind'] == 'finish'}
    require(len(starts) == len(finished) and starts.keys() == finished.keys())
    for ident, row in finished.items():
        require(row['argv'] == starts[ident]['argv'])
        require(row['exit_code'] in (0, 1))
        if row['exit_code'] == 0:
            v = json.loads(row['stdout'])
            require(v['source_host_access_attempts'] == 0)
            require(v['sqlite_memory']['after_close']['current_bytes'] == 0)
    expected_depths = [1,10,1000] if d['pilot'] else [1,1000,1000000]
    inventories = [0,1000] if d['pilot'] else [0,10000000,100000000]
    require(d['depths'] == expected_depths and d['inventory_unrelated'] == inventories)
    require([p['unrelated'] for p in d['phases']] == inventories)
    n = 3 if d['pilot'] else 100
    require(d['samples_per_arm'] == n)
    stats = []
    for phase in d['phases']:
        counts = phase['audit']['counts']; max_depth = max(expected_depths)
        require(counts == {'records': max_depth+4+phase['unrelated'], 'edges': max_depth+5, 'bindings': 3, 'leases': 0})
        require([(x['depth'],x['edge_walk_rows']) for x in phase['audit']['controls']] == [(x,x) for x in expected_depths])
        require(len(phase['rows']) == 3*(n+1))
        for depth in expected_depths:
            for arm in ['restart','warm']:
                rows = [x for x in phase['rows'] if x['depth'] == depth and x['arm'] == arm]
                require(len(rows) == (n if arm == 'restart' else 1))
                lookups=[]; release=[]; integrity=[]
                for row in rows:
                    native = finished[row['id']]
                    require(all(native[k] == v for k,v in row.items() if k not in ('depth','arm','sample','value')))
                    value = json.loads(native['stdout']); require(value == row['value'])
                    require(value['result']['root'] == d['roots'][str(depth)]['id'])
                    require(value['record_reads'] == (1 if arm == 'restart' else n))
                    require(value['source_host_access_attempts'] == value['result']['source_reads'] == 0)
                    for s in value['samples']:
                        access = s['lookup']['sql_access']
                        require(access == {'denied': 0, 'reads': {'bindings': 4, 'records': 5}, 'writes': {'leases': 1}})
                        lookups.append(s['lookup']['lookup_ns']); integrity.append(s['lookup']['integrity_ns']); release.append(s['release_ns'])
                require(len(lookups) == n)
                stats.append({'depth': depth, 'unrelated': phase['unrelated'], 'arm': arm,
                    'lookup_ms': quantiles([x/1e6 for x in lookups]), 'integrity_ms': quantiles([x/1e6 for x in integrity]),
                    'release_ms': quantiles([x/1e6 for x in release]),
                    'open_ms': quantiles([x['value']['open_ns']/1e6 for x in rows]),
                    'native_ms': quantiles([x['value']['native_wall_ns']/1e6 for x in rows]),
                    'observed_completion_ms': quantiles([x['observable_completion_ns']/1e6 for x in rows]),
                    'os_cpu_ms': quantiles([x['os_process_cpu_ns']/1e6 for x in rows]),
                    'peak_rss_bytes': quantiles([x['os_peak_rss_bytes_at_completion'] for x in rows]),
                    'sqlite_peak_bytes': quantiles([x['value']['sqlite_memory']['after_close']['peak_bytes'] for x in rows]),
                    'warm_p95_le_1ms': max(sorted(lookups)[math.ceil(.95*n)-1],0) <= 1000000 if arm == 'warm' else None})
    require({x['case'] for x in d['negatives']} == {'missing_context','missing_label','revoked','missing_root','corrupt_payload','wrong_type'})
    messages = {'missing_context':'exact miss', 'missing_label':'exact miss', 'revoked':'exact miss',
                'missing_root':'FOREIGN KEY constraint failed', 'corrupt_payload':'record integrity/type mismatch',
                'wrong_type':'record integrity/type mismatch'}
    for case in d['negatives']:
        row = case['row']; native = finished[row['id']]
        require(native['exit_code'] == 1 and not native['stdout'])
        require(messages[case['case']] in native['stderr'])
    require(d['final_audit']['counts']['leases'] == 0)
    return {'host':d['host'], 'pilot':d['pilot'], 'checks':checks, 'status':'pass',
            'result_sha256':sha(folder/'result.json'), 'commands_sha256':sha(folder/'native/commands.jsonl'),
            'preparation_sha256':sha(folder/'preparation.jsonl'), 'native_invocations':len(finished),
            'roots':d['roots'], 'stats':stats, 'db_bytes':d['final_audit']['db_bytes'],
            'warm_proposal_status':'pass' if all(x['warm_p95_le_1ms'] for x in stats if x['arm']=='warm') else 'failed',
            'warm_proposal_passes':sum(x['warm_p95_le_1ms'] is True for x in stats),
            'warm_proposal_rows':sum(x['arm']=='warm' for x in stats)}


def main():
    p=argparse.ArgumentParser(); p.add_argument('--result',action='append',required=True); p.add_argument('--output',required=True)
    a=p.parse_args(); out=Path(a.output); assert not out.exists()
    values=[audit(Path(x)) for x in a.result]
    if len(values)==2:
        assert values[0]['roots']==values[1]['roots']
    summary={'status':'pass','status_scope':'receipt integrity and finite correctness audit; not all performance gates',
        'warm_proposal_status':'pass' if all(x['warm_proposal_status']=='pass' for x in values) else 'failed',
        'audit_checks':sum(x['checks'] for x in values),'results':values,
        'qualification':'finite P04 structural evidence; G2 remains open; no true cold-cache or P05 claim'}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='results'}))


if __name__=='__main__': main()
