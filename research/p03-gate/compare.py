"""Uninstrumented P03 follow-up: full reads and unchanged mixed lifecycle."""
import argparse
import json
import os
import shutil
from pathlib import Path
from diagnose import Runner, sha, oracle

p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
p.add_argument('--host', required=True)
a = p.parse_args()
base = Path(a.root)
out = base / 'p03-gate-comparison'
out.mkdir(exist_ok=False)
os.environ.pop('PBE_ROCKS_BLOOM', None)
builds = {v:json.loads((base / f'build-{v}/build.json').read_text()) for v in ['v9', 'pg1']}
for v, b in builds.items():
    assert sha(Path(b['binary']['path'])) == b['binary']['sha256']
assert json.loads((base / 'p03-gate-qualification2/result.json').read_text())['status'] == 'pass'
assert json.loads((base / 'correctness-pg1/result.json').read_text())['binary'] == builds['pg1']['binary']
assert json.loads((base / 'p03-lifetime-pg1/result.json').read_text())['binary'] == builds['pg1']['binary']
assert json.loads((base / 'p03-gate-diagnostic/result.json').read_text())['status'] == 'pass'
for path in [Path(__file__), Path(__file__).with_name('CANDIDATE.md')]:
    shutil.copy2(path, out / path.name)
runners = {v:Runner(b['binary']['path'], out / f'native-{v}') for v, b in builds.items()}
rows = []

def call(variant, backend, path, op, stage, block, warmup=False, **kw):
    cfg = dict(backend=backend,path=str(path),op=op,budget_mib=256,**kw)
    row = runners[variant].call(cfg)
    item = dict(version=variant,backend=backend,stage=stage,block=block,warmup=warmup,config=cfg,**row)
    rows.append(item)
    with (out / 'rows.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps(item) + '\n')
    return row['value']['result']

for block in range(3):
    for distribution in ['uniform','sequential','zipf08','zipf12']:
        for kind in (['sqlite','rocks'] if block % 2 == 0 else ['rocks','sqlite']):
            sums = []
            for version in (['v9','pg1'] if block % 2 == 0 else ['pg1','v9']):
                for warmup in [True,False]:
                    count = 100000 if distribution == 'uniform' else 20000
                    r = call(version,kind,base / f'p03-gate-diagnostic/{kind}-inventory','read','point',block,
                             warmup=warmup,count=count,inventory=100000000,distribution=distribution,seed=42+block)
                    assert r['verified'] == r['operations'] == count
                    s = r['details']['oracle_sum']
                    if distribution == 'uniform':
                        assert s == oracle(count,100000000,42+block)
                    if distribution == 'sequential':
                        assert s == count * (count - 1) // 2
                    sums.append(s)
                    print(json.dumps(dict(stage='point',block=block,distribution=distribution,backend=kind,
                                          version=version,warmup=warmup,rps=count*1e9/r['wall_ns'])),flush=True)
            assert len(set(sums)) == 1

for block in range(3):
    for kind in (['sqlite','rocks'] if block % 2 == 0 else ['rocks','sqlite']):
        for version in (['v9','pg1'] if block % 2 == 0 else ['pg1','v9']):
            path = out / f'lifecycle-{block}-{kind}-{version}'
            for payload_version in [0,1]:
                call(version,kind,path,'ingest','lifecycle',block,count=100000,batch=1024,sizes='mixed',version=payload_version)
                call(version,kind,path,'read','lifecycle',block,count=100000,inventory=100000,distribution='sequential',sizes='mixed',version=payload_version)
            call(version,kind,path,'cursor','lifecycle',block,count=100000,batch=128)
            call(version,kind,path,'delete','lifecycle',block,start=50000,count=50000)
            for op in ['relocate','gc','compact']:
                call(version,kind,path,op,'lifecycle',block)
            call(version,kind,path,'read','lifecycle',block,count=50000,inventory=50000,distribution='sequential',sizes='mixed',version=1)
            print(json.dumps(dict(stage='lifecycle',block=block,backend=kind,version=version)),flush=True)
assert len(rows) == 216
(out / 'result.json').write_text(json.dumps(dict(status='pass',host=a.host,builds=builds,rows=rows),indent=2),encoding='utf-8')
print(json.dumps(dict(status='pass',host=a.host,rows=len(rows))),flush=True)
