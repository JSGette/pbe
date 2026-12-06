"""Replay immutable archives, not just PASS flags. Requires psutil Python env."""
import hashlib,io,json,math,statistics,tomllib,zipfile
from pathlib import Path
from proof import model_oracle,replay_stress,budget_check,oracle,MiB
HERE=Path(__file__).parent;checks=0;hosts={};source_sets={};model=model_oracle(10000);timelines={}
def require(v):
    global checks
    assert v;checks+=1
def parse(z,path):return json.loads(z.read(path))
for host in ['windows','wsl']:
    m=json.loads((HERE/f'evidence/{host}-manifest.json').read_text());path=HERE/'evidence'/m['archive'];require(hashlib.sha256(path.read_bytes()).hexdigest()==m['archive_sha256']);require(path.stat().st_size==m['archive_bytes'])
    with zipfile.ZipFile(path) as z:
        require(set(z.namelist())==set(m['files']));starts={};finishes={}
        for name,meta in m['files'].items():
            data=z.read(name);require(len(data)==meta['bytes']);require(hashlib.sha256(data).hexdigest()==meta['sha256'])
            if name.endswith('/commands.jsonl'):
                local_start=set();local_end=set()
                for line in data.splitlines():
                    r=json.loads(line)
                    if r['kind']=='start':require(r['id'] not in starts);starts[r['id']]=r;local_start.add(r['id'])
                    if r['kind']=='finish':require(r['id'] in local_start and r['id'] not in finishes);require(r['argv']==starts[r['id']]['argv']);finishes[r['id']]=r;local_end.add(r['id'])
                require(local_start==local_end)
        build=parse(z,'build-b4/build.json');require(build['status']=='pass');require(build['binary']['sha256']==m['binary_hashes']['build-b4']);require(all(c['exit_code']==0 for c in build['commands']))
        for name,digest in build['sources'].items():require(hashlib.sha256(z.read('build-b4/source/'+name)).hexdigest()==digest)
        source_sets[host]=build['sources'];perf=tomllib.loads(z.read('build-b4/source/Cargo.toml').decode())['profile']['perf'];require(perf['opt-level']==3 and perf['lto']=='fat' and perf['codegen-units']==1);require('target-cpu=native' in build['environment']['RUSTFLAGS'])
        prefix=f'budget-{host}-proof-b4/';rows=parse(z,prefix+'proof-rows.json');proof=parse(z,prefix+'summary.json');require(proof['status']=='pass')
        for row in rows:
            finish=finishes[row['id']];require(finish['stdout']==row['stdout'] and finish['exit_code']==row['exit_code']);require(json.loads(finish['argv'][1])==row['config'])
            require(row['exit_code'] in [0,2]);cap=row['config'].get('ram_mib',128)*MiB
            if row['config'].get('ram_mib'):require(row['os_peak_rss_bytes_at_completion']<=cap)
            value=row['value'];action=row['config'].get('action')
            if action=='model':require(all(value['result']['result'][k]==v for k,v in model.items()))
            if row['config']['op']=='budget-session':
                for entry in value['result']['rows']:budget_check(entry['budget']['last_operation'],cap);checks+=1
            if row['config']['op']=='composition':budget_check(value['memory_budget']['last_operation'],cap);checks+=1
        raw=z.read(prefix+'stress/schedules.jsonl');stress=replay_stress(io.BytesIO(raw),10000,64*MiB);require(stress==proof['stress']);checks+=10000
        final=rows[-1]['value']['result']['result'];require(hashlib.sha256(raw).hexdigest()==final['receipt_sha256']);require(final['same_process'])
        comp=f'budget-{host}-composition-b4/';cs=parse(z,comp+'summary.json');require(cs['status']=='pass');cases=parse(z,comp+'cases.json');require(len(cases)==cs['cases']==34)
        for row in parse(z,comp+'rows.json'):
            require(row['id'] in finishes);require(row['exit_code'] in [0,2,86]);require(row['stdout']==finishes[row['id']]['stdout'])
            if row['value'] and row['value'].get('memory_budget'):
                budget_check(row['value']['memory_budget']['last_operation'],128*MiB);checks+=1
        cp=f'budget-{host}-cancel-b4/';cancel=parse(z,cp+'summary.json');cr=parse(z,cp+'observations.json');require(len(cr)==1000)
        for r in cr:
            raw=finishes[r['id']];cfg=json.loads(raw['argv'][1]);v=json.loads(raw['stdout']);require(raw['exit_code']==0 and r['native_ns']==v['native_ns']);e=v['result']['result'];require(e['hit'] is False and e['published'] is False and e['eval']['epoch_fenced'] and e['eval']['late_completion_rejected']);require(cfg['cancel_all'] and cfg['workers']==r['workers'] and cfg['requests']==r['requests']);budget_check(v['memory_budget']['last_operation'],64*MiB);checks+=1
        require(len({(r['block'],r['shape'],r['workers'],r['requests']) for r in cr})==1000);ct=sorted(r['native_ns'] for r in cr);require(ct[989]==cancel['p99_full_request_ns']<=10**9);require(max(ct)==cancel['max_full_request_ns'])
        bp=f'budget-{host}-bench-b4/';obs=parse(z,bp+'observations.json');require(len(obs)==192);require(sum(r['phase']=='measure' for r in obs)==160);stats=[]
        qualification_ids=[r['id'] for r in rows]+[r['id'] for r in parse(z,comp+'rows.json')]+[r['id'] for r in cr]
        bench_ids=[r['id'] for r in parse(z,bp+'rows.json')];timelines[host]=dict(qualification_end=max(finishes[i]['utc'] for i in qualification_ids),bench_start=min(starts[i]['utc'] for i in bench_ids),bench_end=max(finishes[i]['utc'] for i in bench_ids))
        for row in obs:
            require(row['id'] in finishes);require(row['stdout']==finishes[row['id']]['stdout']);cfg=row['config'];a=row['value']['result']['result'];o=oracle('chain',cfg['count']);require(a['root']==o['root'] and a['value']==o['value'] and a['hit']==(cfg['action']=='exact'))
            if cfg['budget_mode']=='enforce':budget_check(row['value']['memory_budget']['last_operation'],cfg['ram_mib']*MiB);checks+=1
            require(row['os_peak_rss_bytes_at_completion']<=cfg['ram_mib']*MiB)
        for mib in [64,128,256,512]:
            for n in [1000,10000]:
                for action in ['exact','build']:
                    by_mode={mode:sorted([r for r in obs if r['phase']=='measure' and r['config']['ram_mib']==mib and r['config']['count']==n and r['config']['action']==action and r['config']['budget_mode']==mode],key=lambda r:r['block']) for mode in ['enforce','observe']}
                    require(all(len(v)==5 and [r['block'] for r in v]==list(range(5)) for v in by_mode.values()))
                    native={k:[r['value']['native_ns'] for r in v] for k,v in by_mode.items()};ratios=[x/y for x,y in zip(native['enforce'],native['observe'])]
                    stats.append(dict(ram_mib=mib,count=n,action=action,enforced_median_ms=statistics.median(native['enforce'])/1e6,observe_median_ms=statistics.median(native['observe'])/1e6,paired_ratio_median=statistics.median(ratios),paired_ratio_min=min(ratios),paired_ratio_max=max(ratios),enforced_max_rss_bytes=max(r['os_peak_rss_bytes_at_completion'] for r in by_mode['enforce'])))
        hosts[host]=dict(binary_sha256=build['binary']['sha256'],proof=proof,stress=stress,cancel_upper_bound=cancel,charged_peak_bytes=final['max_peak_charged_bytes'],stress_rust_peak_bytes=final['max_rust_bytes'],stress_sqlite_peak_bytes=final['max_sqlite_bytes'],stress_rss_bytes=rows[-1]['os_peak_rss_bytes_at_completion'],composition_cases=cs['cases'],performance=stats,measurements=160,warmups=32)
require(source_sets['windows']==source_sets['wsl'])
require(min(t['bench_start'] for t in timelines.values())>max(t['qualification_end'] for t in timelines.values()))
require(timelines['windows']['bench_end']<timelines['wsl']['bench_start'] or timelines['wsl']['bench_end']<timelines['windows']['bench_start'])
result=dict(status='pass',checks=checks,decision='qualify-b4-finite-composition-admission',hosts=hosts,g2='incomplete',m0='incomplete',scope='coarse component reservation windows and independent observed heap/native/RSS; not per-object allocator ownership or shared CAS256 100M qualification')
(HERE/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(status='pass',checks=checks,decision=result['decision'],stress={h:v['stress'] for h,v in hosts.items()})))
