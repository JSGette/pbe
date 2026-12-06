"""Real-process bounded retention, crash recovery and admission corpus."""
import argparse,json,subprocess,time
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);cases=[];holders=[]
def case(name,**kw):cases.append(dict(case=name,**kw));save(c.out/'cases.json',cases)
def fresh(name,q=32):
    path=c.out/name;c.call(path,'init',quota=q*MiB);return path
def hold(path,action='hold',**kw):
    h=Interactive(c,path,action,**kw);holders.append(h);return h
def read_held(h,i):assert h.send('read')['sha256']==digest(i)
def catalog(path,ids):
    rows=verify_catalog(path);assert [r['id'] for r in rows]==sorted(ids);return rows
try:
    for q in [16,32,64]:
        path=fresh(f'held-{q}',q);n=(q-8)//2
        for i in range(n):c.call(path,'put',id=i)
        h1=hold(path,id=0);h2=hold(path,id=1)
        for _ in range(3):
            v=c.call(path,'put',id=999,expect=2);assert 'Backpressure: total pack capacity' in v['value']['error']
        c.call(path,'delete',first=0,count=n//2)
        moved=c.call(path,'relocate');assert moved['result']['complete'] and moved['result']['moved']==n//2
        assert c.call(path,'gc')['result']['pinned'];read_held(h1,0);read_held(h2,1)
        h1.close();assert c.call(path,'gc')['result']['pinned'];read_held(h2,1)
        c.call(path,'put',id=999,expect=2);h2.close(kill=True)
        gc=c.call(path,'gc');assert not gc['result']['pinned'] and gc['result']['reclaimed_bytes']==n*MiB
        c.call(path,'put',id=999);rows=catalog(path,[*range(n//2,n),999])
        case('two-readers-bounded-retention',quota_mib=q,old_pack_bytes=n*MiB,retained_migration=moved['inventory'],gc=gc['result'],catalog=rows)
    for fault in ['quota_after_reserve','after_pack_write','after_pack_sync','before_index_commit','after_index_commit']:
        path=fresh('fault-'+fault);c.call(path,'put',id=0);h=hold(path,id=0)
        c.call(path,'put',id=1,fault=fault,expect=86)
        before=inventory(path);recover=c.call(path);committed=fault=='after_index_commit'
        expected_trim=MiB if fault in ['after_pack_write','after_pack_sync','before_index_commit'] else 0
        assert recover['recovery']['trimmed_uncommitted_bytes']==expected_trim
        read_held(h,0);h.close();rows=catalog(path,[0,1] if committed else [0])
        if not committed:c.call(path,'put',id=1)
        case('publication-fault',fault=fault,committed=committed,trimmed=expected_trim,before=before,catalog=rows)
    for fault in ['quota_after_relocation_start','quota_during_relocation']:
        path=fresh('move-'+fault)
        for i in range(8):c.call(path,'put',id=i)
        h=hold(path,id=0);c.call(path,'delete',first=0,count=4)
        c.call(path,'relocate',fault=fault,expect=86);assert c.call(path)['result']['pending']
        blocked=c.call(path,'put',id=999,expect=2);assert 'relocation pending' in blocked['value']['error']
        resume=c.call(path,'relocate');assert resume['result']['complete']
        assert resume['result']['moved']==(4 if fault=='quota_after_relocation_start' else 2)
        assert c.call(path,'gc')['result']['pinned'];read_held(h,0);h.close(kill=True);c.call(path,'gc')
        case('resumable-relocation',fault=fault,resumed=resume['result'],catalog=catalog(path,range(4,8)))
    for fault in ['after_pack_write','after_pack_sync','before_index_commit','after_index_commit']:
        path=fresh('resume-tail-'+fault)
        for i in range(8):c.call(path,'put',id=i)
        h=hold(path,id=0);c.call(path,'delete',first=0,count=4)
        first=c.call(path,'relocate',steps=1);assert not first['result']['complete'] and first['result']['moved']==2
        c.call(path,'relocate',fault=fault,expect=86)
        recovered=c.call(path);committed=fault=='after_index_commit'
        assert recovered['recovery']['trimmed_uncommitted_bytes']==(0 if committed else 2*MiB)
        last=c.call(path,'relocate');assert last['result']['complete'] and last['result']['moved']==(0 if committed else 2)
        read_held(h,0);h.close();c.call(path,'gc')
        case('relocation-tail-fault',fault=fault,committed=committed,recovery=recovered['recovery'],catalog=catalog(path,range(4,8)))
    path=fresh('snapshot-backpressure');c.call(path,'put',id=0)
    con=sqlite3.connect(path/'index.db');con.execute('BEGIN');con.execute('SELECT * FROM records').fetchall()
    try:
        c.call(path,'put',id=1);before=inventory(path)
        blocked=c.call(path,'put',id=2,expect=2)
        assert 'Backpressure: checkpoint busy' in blocked['value']['error']
        assert blocked['process_wall_ns']<1_000_000_000 and inventory(path)['packs']==before['packs']
    finally:con.rollback();con.close()
    c.call(path,'put',id=2);case('checkpoint-backpressure',blocked_wall_ns=blocked['process_wall_ns'],catalog=catalog(path,[0,1,2]))
    path=fresh('cancel-reservation');cancels=[]
    for i in range(5):
        h=hold(path,'reserve-put',id=i)
        v=c.call(path,'put',id=100,expect=2);assert 'writer busy' in v['value']['error']
        response=h.close(command='cancel');assert response['value']['result']['cancelled'];cancels.append(response['elapsed_ns'])
        assert c.call(path)['inventory']['pack_bytes']==0
    h=hold(path,'reserve-put',id=0);h.close(kill=True);assert c.call(path)['inventory']['pack_bytes']==0
    c.call(path,'put',id=0);case('reservation-cancel-and-owner-death',cancel_ns=cancels,catalog=catalog(path,[0]))
    path=fresh('metadata-arena');c.call(path,'put',id=0);h=hold(path,id=0)
    full=c.call(path,'metadata-fill');assert 'full' in full['result']['stopped'].lower()
    index_full=c.call(path,'index-fill');assert 'full' in index_full['result']['stopped'].lower()
    assert c.call(path)['recovery']['trimmed_uncommitted_bytes']==128*32
    read_held(h,0);h.close();case('metadata-arena-full',result=full['result'],index_result=index_full['result'],inventory=index_full['inventory'],catalog=catalog(path,[0,*range(10000,10000+index_full['result']['inserted'])]))
    path=fresh('concurrent-writers',16);accepted=[];attempts=[];samples=[];stop=threading.Event()
    def watch():
        while not stop.is_set():samples.append(inventory(path)['total']);stop.wait(.001)
    monitor=threading.Thread(target=watch);monitor.start()
    try:
        for wave in range(8):
            processes=[]
            for i in range(8):
                ident=wave*8+i;config=dict(op='quota',action='put',path=str(path),id=ident);argv=[str(c.binary),json.dumps(config)]
                c.runner.log(dict(kind='concurrent_start',id=ident,argv=argv));processes.append((ident,subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.PIPE)))
            for ident,proc in processes:
                out,err=proc.communicate(timeout=30);v=json.loads(out);row=dict(kind='concurrent_finish',id=ident,exit_code=proc.returncode,stdout=out.decode(),stderr=err.decode())
                c.runner.log(row);attempts.append(row)
                if proc.returncode==0:assert v['result']['result']['sha256']==digest(ident);accepted.append(ident)
                else:assert proc.returncode==2 and 'Backpressure' in v['error'],v
            assert inventory(path)['packs']<=4*MiB
            if len(accepted)==4:break
        assert len(accepted)==4
    finally:stop.set();monitor.join()
    assert max(samples)<=16*MiB
    case('concurrent-producers',attempts=attempts,accepted=accepted,sampled_peak=max(samples),catalog=catalog(path,accepted))
    # Legacy negative control: every individual active pack obeys 8MiB,
    # while three relocations retain 32MiB in aggregate.
    path=c.out/'legacy';legacy=[]
    base=dict(path=str(path),backend='sqlite',budget_mib=32,quota=8*MiB)
    legacy.append(c.runner.call(dict(**base,op='ingest',count=8,sizes=str(MiB),batch=1)))
    argv=[str(c.binary),json.dumps(dict(op='pin-file',path=str(path)))]
    c.runner.log(dict(kind='legacy_pin_start',argv=argv));pin=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    first=json.loads(OriginalRunner.line(c.runner,pin,30));assert first['event']=='pin-held'
    try:
        for _ in range(3):legacy.append(c.runner.call(dict(**base,op='relocate')))
        state=inventory(path);assert state['packs']==32*MiB and state['total']>24*MiB
    finally:
        pin.stdin.write(b'\n');pin.stdin.flush();out,err=pin.communicate(timeout=30)
        c.runner.log(dict(kind='legacy_pin_finish',exit_code=pin.returncode,stdout=out.decode(),stderr=err.decode()));assert pin.returncode==0
    case('legacy-active-pack-quota-counterexample',candidate_total_quota=24*MiB,inventory=state,rows=legacy,catalog=catalog(path,range(8)))
    result=dict(status='pass',host=a.host,binary_sha256=sha(c.binary),cases=cases,case_count=len(cases),calls=len(c.rows))
    save(c.out/'result.json',result);print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
except Exception as error:
    save(c.out/'failure.json',dict(type=type(error).__name__,error=str(error),completed_cases=len(cases)));raise
finally:
    for h in holders:
        if h.p.poll() is None:h.close(kill=True)
