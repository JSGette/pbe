"""Independent value/lifetime oracle; receipts remain on the selected SSD."""
import argparse,hashlib,json,math,sqlite3,struct,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'composition'))
from common import Campaign,save,sha,ident,verify_catalog,MiB

def oracle(shape,n):
    blob=ident('blob',b'7\n');plan=ident('plan',json.dumps(dict(count=n,shape=shape),sort_keys=True,separators=(',',':')).encode(),[blob]);ctx=ident('context',b'composition/v1',[plan])
    value=n if shape=='io' else n*8 if shape=='hot-io' else n*17 if shape=='atomic' else n+6
    return dict(context=ctx.hex(),root=ident('target',value.to_bytes(8,'little',signed=True),[ctx]).hex(),value=value)

def randoms(seed):
    x=seed+1
    while True:
        x=(x*6364136223846793005+1442695040888963407)&((1<<64)-1);yield x

def model_oracle(seeds):
    h=hashlib.sha256();accepted=denied=0
    for seed in range(seeds):
        r=randoms(seed);slots=[None]*8;used=0
        for step in range(64):
            op=next(r)%3;slot=next(r)%8;amount=next(r)%6145;ok=0
            if op==0:
                used-=slots[slot] or 0;slots[slot]=None;ok=1
            elif slots[slot] is None:
                if used+amount<=4096:slots[slot]=amount;used+=amount;accepted+=1;ok=1
                else:denied+=1
            h.update(struct.pack('<7Q',seed,step,op,slot,amount,ok,used))
    return dict(trace_sha256=h.hexdigest(),accepted=accepted,denied=denied)

def budget_check(b,cap):
    assert b['charged_bytes']==12*MiB and b['active_leases']==2
    assert b['acquired']-b['released']==2
    assert b['peak_charged_bytes']<=cap
    assert b['rust']['rust_peak_bytes']<=b['peak_heap_window_bytes']
    assert b['sqlite_live_bytes']==0 and b['sqlite_peak_bytes']<=cap//4

def replay_stress(path,seeds,cap):
    cancellations=[];groups=set();running=0;count=0
    for seed,line in enumerate(path.open() if isinstance(path,Path) else path):
        v=json.loads(line);assert v['seed']==seed;r=randoms(seed)
        shape='io' if seed%2==0 else 'hot-io';n=(next(r)>>32)%7+1;workers=[1,4,8,16][(next(r)>>32)%4];requests=[1,2,4,16,64][(next(r)>>32)%5];delay=(next(r)>>32)%3;mode=seed%3
        assert all(v[k]==x for k,x in dict(shape=shape,count=n,workers=workers,requests=requests,delay_ms=delay,mode=mode).items())
        o=oracle(shape,n);assert v['context']==o['context'];a=v['result'];e=a['eval'];cancelled=mode==2 or mode==1 and requests==1
        assert a['hit'] is False and a['published'] is not cancelled
        assert len(e['roots'])==requests and e['remaining_waits']==0 and e['io_errors']==0
        assert e['worker_peak_active']<=workers and e['cancelled']==(mode!=0)
        if cancelled:
            assert e['epoch_fenced'] and e['late_completion_rejected'] and e['admitted_after_cancel']==0 and e['executed_after_cancel']==0
            assert not any(x['active'] for x in e['roots']);cancellations.append(e['cancellation_ns']+e['worker_join_ns'])
        else:
            assert a['root']==o['root'] and a['value']==o['value']
            assert sum(x['active'] for x in e['roots'])==requests-(mode==1)
            assert all(x['state']==2 and x['value']==o['value'] for x in e['roots'] if x['active'])
            assert e['io_completed']==(n if shape=='io' else 1)==e['worker_completed']
            assert e['executed']==(n+1 if shape=='io' else n+2)
        budget_check(v['budget'],cap);groups.add((shape,workers,requests,mode));running+=e['worker_peak_active']>0;count+=1
    assert count==seeds
    p99=sorted(cancellations)[math.ceil(len(cancellations)*.99)-1];assert p99<=10**9
    if seeds>=10000:assert len(groups)==2*4*5*3 and running>0
    return dict(seeds=count,groups=len(groups),observed_running_workers=running,cancelled_schedules=len(cancellations),cancel_cleanup_p99_ns=p99,cancel_cleanup_max_ns=max(cancellations))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);p.add_argument('--seeds',type=int,default=10000);a=p.parse_args()
    c=Campaign(a.root,a.version,a.name,a.host);rows=[];cases=[]
    for f in HERE.iterdir():
        if f.suffix in ('.py','.rs','.md'):(c.out/'harness'/('budget-'+f.name)).write_bytes(f.read_bytes())
    def call(config,expect=0):
        row=c.runner.call(config,expect=expect);rows.append(dict(config=config,**row));save(c.out/'proof-rows.json',rows);return row['value']['result'] if expect==0 else row['value']
    v=call(dict(op='budget-probe',action='model',seeds=10000))['result'];expected=model_oracle(10000);assert all(v[k]==x for k,x in expected.items());assert len(v['contention'])==64 and all(x==dict(admitted=4,held_bytes=1024,after=0) for x in v['contention']);cases.append(dict(case='model',**expected));print('model passed',flush=True)
    wd=c.out/'worker-inputs';wd.mkdir();v=call(dict(op='budget-probe',action='workers',path=str(wd),ram_mib=64))['result'];assert len(v['rows'])==16
    for row in v['rows']:
        assert row['ok']==(row['mode']=='valid') and row['after_bytes']==12*MiB
        assert row['held_bytes']==12*MiB+row['workers']*(2*MiB+65536)
        if row['mode']=='checksum':assert 'checksum' in row['error']
        if row['mode']=='short':assert 'short' in row['error']
    cases.append(dict(case='worker-inputs',rows=16));print('worker errors passed',flush=True)
    for mib in [64,128,256,512]:
        cap=mib*MiB;path=c.out/f'pressure-{mib}';source=c.out/f'source-{mib}';source.write_bytes(b'7\n');limit=cap//8
        def cmd(action,**kw):return dict(action=action,path=str(path),**kw)
        chain=oracle('chain',100);io=oracle('io',3);atomic=oracle('atomic',limit);oversize=oracle('atomic',limit+1)
        commands=[cmd('init',quota=128*MiB)]
        for shape,n in [('chain',100),('io',3),('atomic',limit),('atomic',limit+1)]:commands.append(cmd('seal',source=str(source),shape=shape,count=n))
        setup=call(dict(op='budget-session',ram_mib=mib,commands=commands));source.unlink();assert len(setup['rows'])==5
        commands=[cmd('heap-exhaust',expect_error=True),cmd('inspect'),cmd('build',context=chain['context'],pressure_bytes=cap-12*MiB-cap//4-4*MiB+1,expect_error=True),cmd('build',context=io['context'],pressure_bytes=cap-12*MiB-cap//4-8*MiB,workers=16,expect_error=True),cmd('build',context=io['context'],workers=16),cmd('build',context=atomic['context'],pressure_bytes=cap-12*MiB-cap//4-8*MiB-limit),cmd('build',context=oversize['context'],expect_error=True),cmd('build',context=chain['context']),cmd('exact',context=chain['context'])]
        v=call(dict(op='budget-session',ram_mib=mib,commands=commands))
        for row in v['rows']:budget_check(row['budget']['last_operation'],cap)
        for i in [0,2,3,6]:assert 'ResourceExhausted' in v['rows'][i]['error'],v['rows'][i]
        for i,o in [(4,io),(5,atomic),(7,chain),(8,chain)]:
            z=v['rows'][i]['result']['result'];assert z['value']==o['value'] and z['root']==o['root']
        assert v['rows'][5]['budget']['last_operation']['peak_charged_bytes']==cap
        with sqlite3.connect(path/'index.db') as db:
            assert db.execute("SELECT count(*) FROM cas_waits WHERE k=x'6275646765742d70726f6265'").fetchone()==(0,)
            assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
        cases.append(dict(case='pressure-same-process-retry',ram_mib=mib,catalog=verify_catalog(path)));print('pressure',mib,'passed',flush=True)
    path=c.out/'maintenance'
    def maintenance(action,expect=0,**kw):return call(dict(op='composition',path=str(path),action=action,ram_mib=64,**kw),expect)
    maintenance('init',quota=128*MiB);maintenance('seed',count=10000);v=maintenance('relocate')['result'];assert v['complete'] and v['moved']==10000 and len(v['snapshots'])==32 and v['snapshots_omitted']>0
    budget_check(rows[-1]['value']['memory_budget']['last_operation'],64*MiB);cases.append(dict(case='bounded-maintenance-trace',batches=v['batches'],snapshots=len(v['snapshots']),omitted=v['snapshots_omitted'],catalog=verify_catalog(path)))
    with sqlite3.connect(path/'index.db') as db:
        key,loc=db.execute('SELECT k,v FROM cas_records LIMIT 1').fetchone();db.execute('UPDATE cas_records SET v=? WHERE k=?',(bytes(MiB),key))
    v=maintenance('relocate',expect=2);assert 'bounded schema' in v['error'];budget_check(rows[-1]['value']['memory_budget']['last_operation'],64*MiB)
    with sqlite3.connect(path/'index.db') as db:
        db.execute('UPDATE cas_records SET v=? WHERE k=?',(loc,key));active=db.execute("SELECT v FROM cas_bindings WHERE k=?",(b'active-pack',)).fetchone()[0];db.execute('UPDATE cas_bindings SET v=? WHERE k=?',(b'bad',b'active-pack'))
    assert 'active generation' in maintenance('inspect',expect=2)['error']
    with sqlite3.connect(path/'index.db') as db:db.execute('UPDATE cas_bindings SET v=? WHERE k=?',(active,b'active-pack'))
    policy=path/'quota.json';original=policy.read_bytes();policy.write_bytes(b' '*4097);assert 'bounded input exceeded' in maintenance('inspect',expect=2)['error'];policy.write_bytes(original);assert maintenance('inspect')['result']['records']==10000
    cases.append(dict(case='bounded-metadata-policy-and-generation',checks=3));print('maintenance and input bounds passed',flush=True)
    sd=c.out/'stress';sd.mkdir();v=call(dict(op='budget-probe',action='stress',path=str(sd),ram_mib=64,seeds=a.seeds))['result'];assert sha(sd/'schedules.jsonl')==v['receipt_sha256'];s=replay_stress(sd/'schedules.jsonl',a.seeds,64*MiB);cases.append(dict(case='integrated-stress',**s,catalog=verify_catalog(sd/'store')))
    for row in rows:
        if row['config'].get('ram_mib'):assert row['os_peak_rss_bytes_at_completion']<=row['config']['ram_mib']*MiB
    rss=max(row['os_peak_rss_bytes_at_completion'] for row in rows if row['config'].get('ram_mib')==64);assert rss<=64*MiB
    summary=dict(status='pass',host=a.host,version=a.version,cases=cases,stress=s,max_64_mib_rss_bytes=rss,calls=len(rows));save(c.out/'summary.json',summary);print(json.dumps(summary))
if __name__=='__main__':main()
