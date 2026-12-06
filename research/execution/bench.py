import argparse,math,statistics
from fixtures import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);samples=[];oracles=[]
def sample(block,mode,jobs,**extra):
    row=c.rows[-1];result=row['value']['result'];samples.append(dict(block=block,mode=mode,jobs=jobs,row_id=row['id'],native_ns=row['value']['native_ns'],process_ns=row['process_wall_ns'],parent_rss=row['os_peak_rss_bytes_at_completion'],sampled_tree_rss=row['sampled_tree_peak_rss'],lookup_ns=result.get('result',{}).get('lookup_ns'),**extra))
for block in range(5):
    jobs_order=[1,4,8];jobs_order=jobs_order[block%3:]+jobs_order[:block%3]
    for jobs in jobs_order:
        path,w,plan=fixture(c,f'b{block}-j{jobs}',16);o=seal(c,path,w);v=c.call(path,'build',context=o['context'],jobs=jobs)['result'];sample(block,'cold-actions',jobs);assert v['executed']==17;verify_build(c,path,o,v)
        (w/'inputs/f0').write_bytes(b'changed\n');o=seal(c,path,w);v=c.call(path,'build',context=o['context'],jobs=jobs)['result'];sample(block,'one-input-edit',jobs);assert v['executed']==2 and v['cache_hits']==15;verify_build(c,path,o,v)
        (w/'unused').write_bytes(b'unobserved edit\n');o=seal(c,path,w);v=c.call(path,'build',context=o['context'],jobs=jobs)['result'];sample(block,'unobserved-edit',jobs);assert v['executed']==0 and v['cache_hits']==17;verify_build(c,path,o,v);oracles.append(o)
        if jobs==4:
            quarantine(c,w)
            for repeat in range(20):
                v=c.call(path,'exact',context=o['context'])['result'];assert not v['scheduler_entered'] and set(v['sql_access'])=={'cas_records','cas_bindings'};sample(block,'exact',jobs,repeat=repeat)
    for count in [16,256,1024]:
        base=c.out/f'capture-b{block}-n{count}';base.mkdir();w=base/'workspace';w.mkdir();path=base/'cas';c.call(path,'init',quota=512*MiB)
        for i in range(count):
            folder=w/f'd{i//32}';folder.mkdir(exist_ok=True);(folder/f'f{i}').write_bytes((i.to_bytes(4,'little')*256))
        expected_snapshot=snapshot_oracle(w);v=c.call(path,'capture',workspace=str(w))['result'];sample(block,'capture',count);assert v['snapshot']==expected_snapshot;verify_catalog(path)
    save(c.out/'samples.json',samples);save(c.out/'oracles.json',oracles);print('block',block+1,flush=True)
summary={}
for mode,jobs in sorted({(s['mode'],s['jobs']) for s in samples}):
    rows=[s for s in samples if s['mode']==mode and s['jobs']==jobs];metrics={}
    for metric in ['native_ns','process_ns','parent_rss','sampled_tree_rss','lookup_ns']:
        xs=sorted(r[metric] for r in rows if r[metric] is not None)
        if xs:metrics[metric]=dict(median=statistics.median(xs),p95=xs[math.ceil(.95*len(xs))-1],max=max(xs))
    summary[f'{mode}/{jobs}']=dict(n=len(rows),metrics=metrics)
save(c.out/'summary.json',dict(status='pass',host=a.host,calls=len(c.rows),samples=len(samples),groups=summary,scope='serial fresh processes; tiny trusted hash tool, no delay injection; 1ms file/tree observer active; sampled aggregate RSS is not a hard bound; no device-cold or Bazel ratio'))
