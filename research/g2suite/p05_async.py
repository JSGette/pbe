"""Seeded real-worker schedules, bounded atomic admission and scale matrix."""
import argparse,json,random,shutil
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--proof-only',action='store_true');p.add_argument('--seeds',type=int,default=10000);p.add_argument('--name');a=p.parse_args()
base=Path(a.root);out=base/(a.name or ('p05-async-proof-v9' if a.proof_only else 'p05-async-scale-v9'));out.mkdir(exist_ok=False)
for path in [Path(__file__),Path(__file__).with_name('P05-ASYNC-PROTOCOL.md')]:shutil.copy2(path,out/path.name)
build=json.loads((base/'build-v9/build.json').read_text());r=Runner(build['binary']['path'],out/'native');rows=[];cases=[]
input_=out/'input.bin';input_.write_bytes(bytes([17])*32)
def call(name,**kw):
    cfg=dict(op='eval',path=str(out/(name+'.db')),io_path=str(input_),budget_mib=64)|kw;row=r.call(cfg);v=row['value']['result'];assert v['remaining_waits']==0
    cases.append({'name':name,'id':row['id'],'events':v['events'],'executed':v['executed'],'io_completed':v['io_completed'],'io_errors':v['io_errors'],'cancelled':v['cancelled']})
    if not a.proof_only:rows.append({'name':name,'config':cfg,**row})
    if cfg.get('cancel_all'):
        assert v['epoch_fenced'] and v['admitted_after_cancel']==0 and v['executed_after_cancel']==0 and v['late_completion_rejected']
    elif not cfg.get('expect_io_error'):
        expected_io=1 if cfg['shape']=='hot-io' else cfg['count'];assert v['io_completed']==v['worker_completed']==expected_io and v['io_errors']==0
        assert v['executed']==cfg['count']+(2 if cfg['shape']=='hot-io' else 1)
    assert v['worker_peak_active']<=cfg['workers']
    return row
if a.proof_only:
    for seed in range(a.seeds):
        if seed%250==0:r=Runner(build['binary']['path'],out/f'fuzz-{seed//250:04}')
        rng=random.Random(seed);cfg=dict(shape=rng.choice(['io','hot-io']),count=rng.randrange(1,8),requests=rng.choice([1,2,4,16,64]),workers=rng.choice([1,4,8,16]),quantum=rng.choice([1,7,128]),io_delay_ms=rng.randrange(2))
        if seed%11==0:cfg.update(cancel_at=2,cancel_all=True,cancel_mode='epoch')
        call(f'seed-{seed}',**cfg)
        if seed%1000==0:print(json.dumps({'seeds_finished':seed+1}),flush=True)
    r=Runner(build['binary']['path'],out/'edge-cases')
    call('surviving-subscribers',shape='hot-io',count=100,requests=64,workers=4,io_delay_ms=5,cancel_at=2,cancel_all=False,cancel_mode='epoch')
    for name in ['missing','corrupt']:
        if name=='missing':input_.rename(out/'input-preserved.bin')
        else:input_.write_bytes(b'wrong input bytes'.ljust(32,b'!'))
        row=call(name,shape='io',count=4,workers=4,expect_io_error=True);assert row['value']['result']['io_errors']>0
    input_.write_bytes(bytes([17])*32)
    small=r.call(dict(op='eval',path=str(out/'atomic-small.db'),shape='atomic',count=1<<20,budget_mib=64));assert small['value']['result']['roots'][0]['value']==17*(1<<20)
    large=r.call(dict(op='eval',path=str(out/'atomic-oversize.db'),shape='atomic',count=128<<20,budget_mib=64),expect=2);assert 'ResourceExhausted' in large['value']['error'] and large['os_peak_rss_bytes_at_completion']<64<<20
    rows=[{'name':'atomic-small',**small},{'name':'atomic-oversize',**large}]
else:
    proof=json.loads((base/'p05-async-proof-v9/result.json').read_text());assert proof['binary']==build['binary'] and proof['seeds']==10000
    for block in range(3):
        for cap in [64,128,256,512]:
            for workers in [1,4,8,16]:
                # Dict override is explicit to avoid duplicate constructor keys.
                cfg=dict(shape='io',count=256,requests=64,workers=workers,io_delay_ms=2,cpu_iterations=1000)
                row=call(f'{block}-{cap}-{workers}',**cfg,budget_mib=cap)
                with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'name':f'{block}-{cap}-{workers}','wall_ns':row['value']['result']['wall_ns']})+'\n')
    call('million-hot-io',shape='hot-io',count=1000000,requests=64,workers=16,io_delay_ms=10,budget_mib=256)
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'binary':build['binary'],'seeds':a.seeds if a.proof_only else 0,'cases':cases,'rows':rows},indent=2),encoding='utf-8');print(json.dumps({'status':'pass','cases':len(cases),'rows':len(rows)}))
