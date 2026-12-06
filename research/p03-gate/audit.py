"""Independent archive/command/source verification and frozen gate aggregation."""
import hashlib
import json
import statistics as st
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
checks = 0
hosts = {}
storage = {}

def require(value):
    global checks
    assert value
    checks += 1

def parse(z, name):
    return json.loads(z.read(name))

def oracle(count, n, seed):
    total = 0
    for _ in range(count):
        seed = (6364136223846793005 * seed + 1442695040888963407) % (1 << 64)
        total = (total + seed % n) % (1 << 64)
    return total

for host in ['windows','wsl']:
    manifest = json.loads((HERE / f'evidence/{host}-manifest.json').read_text())
    path = HERE / 'evidence' / manifest['archive']
    require(path.stat().st_size == manifest['archive_bytes'])
    require(hashlib.sha256(path.read_bytes()).hexdigest() == manifest['archive_sha256'])
    with zipfile.ZipFile(path) as z:
        require(set(z.namelist()) == set(manifest['files']))
        starts, finishes = {}, {}
        for name, metadata in manifest['files'].items():
            data = z.read(name)
            require(len(data) == metadata['bytes'])
            require(hashlib.sha256(data).hexdigest() == metadata['sha256'])
            if name.endswith('/commands.jsonl'):
                local_starts, local_finishes = {}, {}
                for line in data.splitlines():
                    r = json.loads(line)
                    if r['kind'] == 'start':
                        require(r['id'] not in starts)
                        starts[r['id']] = r
                        local_starts[r['id']] = r
                    if r['kind'] == 'finish':
                        require(r['id'] in local_starts and r['id'] not in finishes)
                        require(r['argv'] == local_starts[r['id']]['argv'])
                        finishes[r['id']] = r
                        local_finishes[r['id']] = r
                require(set(local_starts) == set(local_finishes))
        storage[host] = {}
        for v in ['v9','pg0','pg1','pgq0b','pgq1a']:
            b = parse(z, f'build-{v}/build.json')
            require(b['binary']['sha256'] == manifest['binary_hashes'][v])
            require(b['status'] == 'pass' and all(c['exit_code'] == 0 for c in b['commands']))
            for name,digest in b['sources'].items():
                require(hashlib.sha256(z.read(f'build-{v}/source/{name}')).hexdigest() == digest)
            profile = tomllib.loads(z.read(f'build-{v}/source/Cargo.toml').decode())['profile']['perf']
            require(profile['opt-level'] == 3 and profile['lto'] == 'fat' and profile['codegen-units'] == 1)
            require('target-cpu=native' in b['environment']['RUSTFLAGS'])
            storage[host][v] = z.read(f'build-{v}/source/src/storage.rs')
        require(storage[host]['v9'] == storage[host]['pgq0b'])
        require(storage[host]['pg1'] == storage[host]['pgq1a'])
        for name in z.namelist():
            if name.startswith('build-v9/source/') and not name.endswith('src/storage.rs'):
                require(z.read(name) == z.read(name.replace('build-v9/', 'build-pg1/', 1)))
        diagnostic = parse(z, 'p03-gate-diagnostic/result.json')
        qualification = parse(z, 'p03-gate-qualification2/result.json')
        comparison = parse(z, 'p03-gate-comparison/result.json')
        for data, count in [(diagnostic,48),(qualification,96),(comparison,216)]:
            require(data['status'] == 'pass' and data['host'] == host and len(data['rows']) == count)
            require(len({r['id'] for r in data['rows']}) == count)
            for r in data['rows']:
                raw = finishes[r['id']]
                require(all(r[k] == v for k,v in raw.items() if k != 'utc'))
                require(r['exit_code'] == 0 and r['value']['status'] == 'pass')
                require(json.loads(r['stdout']) == r['value'])
                require(json.loads(r['argv'][1]) == r['config'])
                require(r['argv'][0] == parse(z,f'build-{r["version"]}/build.json')['binary']['path'])
        for r in qualification['rows']:
            value = r['value']['result']
            require(value['accepted'] == (r['expected'] is not None))
            if r['expected'] is not None:
                require(all(value[k] == v for k,v in r['expected'].items()))
        correctness = parse(z,'correctness-pg1/result.json')
        lifetime = parse(z,'p03-lifetime-pg1/result.json')
        for data in [correctness,lifetime]:
            require(data['status'] == 'pass')
            require(data['binary']['sha256'] == manifest['binary_hashes']['pg1'])
            require(data['count'] == len(data['cases']))
            require(all(c['pass'] for c in data['cases']))
        for r in diagnostic['rows'] + [r for r in comparison['rows'] if r['stage'] == 'point']:
            cfg, value = r['config'], r['value']['result']
            require(value['operations'] == value['verified'] == cfg['count'])
            if cfg['distribution'] == 'uniform':
                require(value['details']['oracle_sum'] == oracle(cfg['count'],cfg['inventory'],cfg['seed']))
            if cfg['distribution'] == 'sequential':
                require(value['details']['oracle_sum'] == cfg['count'] * (cfg['count'] - 1) // 2)
        groups = {}
        for version in ['v9','pg1']:
            groups[version] = {}
            for backend in ['sqlite','rocks']:
                rows = [r for r in comparison['rows'] if r['version'] == version and r['backend'] == backend]
                point = [r for r in rows if r['stage'] == 'point' and not r['warmup']]
                distributions = {}
                for d in ['uniform','sequential','zipf08','zipf12']:
                    selected = [r for r in point if r['config']['distribution'] == d]
                    require(len(selected) == 3 and {r['block'] for r in selected} == {0,1,2})
                    rates = [r['config']['count']*1e9/r['value']['result']['wall_ns'] for r in selected]
                    distributions[d] = dict(samples_per_second=rates,median_per_second=st.median(rates),min_per_second=min(rates))
                life = [r for r in rows if r['stage'] == 'lifecycle']
                require(len(life) == 30)
                totals = [sum(r['process_wall_ns'] for r in life if r['block']==b)/1e9 for b in range(3)]
                ingests = [r for r in life if r['config']['op'] == 'ingest']
                require(len(ingests) == 6)
                writes = [r['config']['count']*1e9/r['value']['result']['wall_ns'] for r in ingests]
                groups[version][backend] = dict(full_reads=distributions,lifecycle_process_seconds=totals,
                    lifecycle_median_seconds=st.median(totals),mixed_node_commits_s=st.median(writes),
                    mixed_node_commits_s_samples=writes,peak_rss_mib=max(r['os_peak_rss_bytes_at_completion'] for r in rows)/(1<<20))
        selected = groups['pg1']['sqlite']
        gates = dict(full_uniform_reads=selected['full_reads']['uniform']['median_per_second']>=100000,
                     mixed_node_commits=selected['mixed_node_commits_s']>=20000,
                     process_memory=selected['peak_rss_mib']<=256,
                     lifecycle_vs_rocks=selected['lifecycle_median_seconds']<=1.2*groups['pg1']['rocks']['lifecycle_median_seconds'],
                     correctness=True)
        profiles = {}
        for backend in ['sqlite','rocks']:
            rs = [r for r in diagnostic['rows'] if r['version']=='pg0' and r['backend']==backend and r['op']=='read' and not r['warmup']]
            profiles[backend] = {k:st.median(r['value']['result']['stats']['profile'][k]['ns']/100000 for r in rs) for k in ['index','metadata','pack_read','checksum']}
        hosts[host] = dict(groups=groups,gates=gates,diagnostic_ns_per_record=profiles,
                           qualification_cases=len(qualification['rows']),correctness_cases=correctness['count'],lifetime_cases=lifetime['count'])
for v in storage['windows']:
    require(storage['windows'][v] == storage['wsl'][v])
summary = dict(status='evidence-verified',checks=checks,hosts=hosts,
               decision='adopt-pg1-adapter' if all(all(h['gates'].values()) for h in hosts.values()) else 'adapter-gate-still-open',
               scope='Warmed full-read and mixed lifecycle adapter qualification only; full G2/G0 remain open')
(HERE / 'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(summary))
