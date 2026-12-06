"""Independent archived query/receipt/source replay and exact gate aggregation."""
import hashlib,json,statistics,tomllib,zipfile
from common_scale import HERE,MiB,ident,oracle,budget
checks=0;hosts={};source_sets={};times={}
def req(v):
    global checks
    assert v;checks+=1
def parse(z,n):return json.loads(z.read(n))
for host in ['windows','wsl']:
    m=json.loads((HERE/f'evidence/{host}-manifest.json').read_text());archive=HERE/'evidence'/m['archive'];req(archive.stat().st_size==m['archive_bytes']);req(hashlib.sha256(archive.read_bytes()).hexdigest()==m['archive_sha256'])
    with zipfile.ZipFile(archive) as z:
        req(set(z.namelist())==set(m['files']));starts={};ends={}
        for name,meta in m['files'].items():
            data=z.read(name);req(len(data)==meta['bytes']);req(hashlib.sha256(data).hexdigest()==meta['sha256'])
            if name.endswith('/commands.jsonl'):
                local=set();done=set()
                for line in data.splitlines():
                    v=json.loads(line)
                    if v['kind']=='start':req(v['id'] not in starts);starts[v['id']]=v;local.add(v['id'])
                    if v['kind']=='finish':req(v['id'] in local and v['id'] not in done);req(v['argv']==starts[v['id']]['argv']);ends[v['id']]=v;done.add(v['id'])
                req(local==done)
        build=parse(z,'build-sc2/build.json');req(build['status']=='pass');req(build['binary']['sha256']==m['binary_hashes']['build-sc2']);req(all(c['exit_code']==0 for c in build['commands']))
        for n,d in build['sources'].items():req(hashlib.sha256(z.read('build-sc2/source/'+n)).hexdigest()==d)
        source_sets[host]=build['sources'];p=tomllib.loads(z.read('build-sc2/source/Cargo.toml').decode())['profile']['perf'];req(p['opt-level']==3 and p['lto']=='fat' and p['codegen-units']==1);req('target-cpu=native' in build['environment']['RUSTFLAGS'])
        for name in ['budget.rs','accounting.rs','async_workers.rs','evaluator.rs','storage.rs','reference/store.rs']:
            req(z.read('build-sc2/source/src/'+name)==z.read('build-b4/source/src/'+name))
        for part,count in [('proof',17),('composition',34)]:
            prefix=f'cas-scale-{host}-{part}-sc2/';s=parse(z,prefix+'summary.json');req(s['status']=='pass' and s['cases']==count)
        # All final native commands have matching output/config and admitted memory.
        for name in z.namelist():
            if name.startswith(f'cas-scale-{host}-') and name.endswith('/rows.json'):
                for row in parse(z,name):
                    req(row['id'] in ends and row['stdout']==ends[row['id']]['stdout']);req(json.loads(ends[row['id']]['argv'][1])==row['config']);req(row['exit_code'] in [0,2,86])
                    if row['value'] and row['value'].get('memory_budget'):
                        cap=row['config'].get('ram_mib',128)*MiB;budget.budget_check(row['value']['memory_budget']['last_operation'],cap);req(row['os_peak_rss_bytes_at_completion']<=cap)
        prefix=f'cas-scale-{host}-campaign-sc2/';stages=parse(z,prefix+'stages.json');req([s['inventory'] for s in stages]==[1000000,10000000,100000000])
        for i,s in enumerate(stages):
            req(s['counts']['counts']['cas_records']==s['inventory']+(7 if i else 0));req(s['counts']['integrity']=='ok');req(s['actual_file_bytes']>s['inventory']*100);req(s['free_before']>s['estimated_growth']+(5<<30));req(s['seed']['seeded']==s['inventory']-(stages[i-1]['inventory'] if i else 0))
        obs=parse(z,prefix+'observations.json');req(len(obs)==102);growth=[];latency=[];reads=[]
        for n in [1000,10000]:
            for requests in [1,64]:
                for action in ['build','exact']:
                    peaks={}
                    for inventory in [1000000,10000000,100000000]:
                        rows=[r for r in obs if r['phase']=='measure' and r['inventory']==inventory and r['config']['count']==n and r['config']['requests']==requests and r['config']['action']==action];req(len(rows)==3);o=oracle('chain',n)
                        for row in rows:
                            v=row['value']['result']['result'];req(v['root']==o['root'] and v['value']==o['value'] and v['hit']==(action=='exact'))
                            if action=='exact':req(not v['evaluator_entered'] and set(v['sql_access'])=={'cas_records','cas_bindings'})
                            else:req(v['eval']['executed']==n and len(v['eval']['roots'])==requests)
                        peaks[inventory]=max(r['os_peak_rss_bytes_at_completion'] for r in rows);latency.append(dict(inventory=inventory,count=n,requests=requests,action=action,median_ms=statistics.median(r['value']['native_ns'] for r in rows)/1e6,max_rss_bytes=peaks[inventory]))
                    ratio=peaks[100000000]/peaks[1000000];growth.append(dict(count=n,requests=requests,action=action,ratio=ratio,pass_growth=ratio<=1.1,peaks=peaks))
        for inventory in [1000000,10000000,100000000]:
            for block in range(3):
                data=z.read(prefix+f'queries-{inventory}-{block}.bin');req(len(data)==4000000);total=0
                for pos in range(0,len(data),40):
                    raw=data[pos+32:pos+40];req(data[pos:pos+32]==ident('unrelated',raw));total=(total+int.from_bytes(raw,'little'))&((1<<64)-1)
                for phase in ['read-warmup','read-measure']:
                    rows=[r for r in obs if r['phase']==phase and r['inventory']==inventory and r['config']['block']==block];req(len(rows)==1);r=rows[0];v=r['value']['result']['result'];req(v['reads']==100000 and v['id_sum']==total and v['trace_sha256']==hashlib.sha256(data).hexdigest() and v['pack_read_bytes']==3400000)
                    if phase=='read-measure':reads.append(dict(inventory=inventory,block=block,reads_per_second=100000*1e9/v['read_ns'],native_ms=r['value']['native_ns']/1e6,max_rss_bytes=r['os_peak_rss_bytes_at_completion']))
        large_prefix=f'cas-scale-{host}-large-sc2/';large=parse(z,large_prefix+'summary.json');req(large['status']=='pass');req(large['main_counts']['counts']['cas_records']==100000016)
        for g in large['graphs']:
            o=oracle(g['shape'],1000000);req(g['root']==o['root'] and g['expected']==o['value']);req(g['executed']==1000000+{'chain':0,'fanout':1,'fanin':2}[g['shape']]);req(g['rss']<=512*MiB);budget.budget_check(g['budget'],512*MiB)
        req([g['shape'] for g in large['graphs']]==['chain','fanout','fanin']);last=b''
        for i in range(1000000):last=ident('scale-link',i.to_bytes(8,'little'),[] if i==0 else [last])
        req(last.hex()==large['closure']['root']);gc=large['gc'];req(gc['kept']['marked']==gc['kept']['removed']==gc['released']['removed']==1000000);req(gc['released']['marked']==0);req(gc['retained_catalog']==dict(records=1000000,edges=999999,bindings=1))
        ids=[r['id'] for folder in [prefix,large_prefix] for r in parse(z,folder+'rows.json')];times[host]=dict(start=min(starts[i]['utc'] for i in ids),end=max(ends[i]['utc'] for i in ids))
        declared=parse(z,prefix+'summary.json');req(declared['numerical_gate']==all(g['pass_growth'] for g in growth))
        hosts[host]=dict(binary_sha256=build['binary']['sha256'],stages=stages,growth=growth,latency=latency,reads=reads,large=large,pass_growth=declared['numerical_gate'],full_read_100m_min_per_second=min(r['reads_per_second'] for r in reads if r['inventory']==100000000))
req(source_sets['windows']==source_sets['wsl']);req(times['windows']['end']<times['wsl']['start'])
for h in hosts.values():h['full_read_reference']=dict(threshold_per_second=100000,pass_all_100m_blocks=h['full_read_100m_min_per_second']>=100000,scope='warmed 100M full reads; not complete P03 cold/lifecycle qualification')
s=dict(status='pass',checks=checks,hosts=hosts,scale_gate=all(h['pass_growth'] for h in hosts.values()),decision='complete-sc2-scale-bridge' if all(h['pass_growth'] for h in hosts.values()) else 'complete-matrix-with-rss-growth-failure',g2='incomplete',m0='incomplete',scope='actual CAS256 growth and million finite graphs/closure; no full cold/P03/G0 or universal allocator claim')
(HERE/'summary.json').write_text(json.dumps(s,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(status='pass',checks=checks,scale_gate=s['scale_gate'],hosts={h:dict(growth=v['pass_growth'],read_100m_min=v['full_read_100m_min_per_second']) for h,v in hosts.items()})))
