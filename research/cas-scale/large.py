"""Million demanded nodes on the actual100M store; separate million closure GC."""
import argparse
from common_scale import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--corpus',required=True);a=p.parse_args();base=Path(a.root);corpus=Path(a.corpus);prior=base/f'cas-scale-{a.host}-campaign-sc2';assert json.loads((prior/'summary.json').read_text())['status']=='pass'
c=Scale(a.root,'sc2',f'cas-scale-{a.host}-large-sc2',a.host);store=prior/'store';graphs=[]
for shape in ['chain','fanout','fanin']:
    o=c.seal(store,shape,1000000);v=c.call(store,'build',context=o['context'],requests=64,quantum=1024)['result'];row=c.rows[-1];assert not v['hit'] and v['published'] and v['root']==o['root'] and v['value']==o['value'];expected=1000000 if shape=='chain' else 1000001 if shape=='fanout' else 1000002;assert v['eval']['executed']==expected and v['eval']['tickets']==expected
    assert len(v['eval']['roots'])==64 and all(r['state']==2 and r['active']==1 for r in v['eval']['roots']);exact=c.call(store,'exact',context=o['context'])['result'];assert exact['root']==o['root'] and not exact['evaluator_entered']
    graphs.append(dict(shape=shape,count=1000000,root=o['root'],expected=o['value'],executed=expected,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],budget=row['value']['memory_budget']['last_operation']));save(c.out/'graphs.json',graphs);print('million graph complete',shape,flush=True)
counts=c.call(store,'scale-count')['result'];assert counts['counts']['cas_records']==100000016
assert shutil.disk_usage(base).free>6<<30
gc=c.out/'gc-store';c.call(gc,'init',quota=32<<30);c.call(gc,'scale-seed',corpus=str(corpus),count=1000000);closure=c.call(gc,'scale-closure',count=1000000)['result'];last=b''
for i in range(1000000):last=ident('scale-link',i.to_bytes(8,'little'),[] if i==0 else [last])
assert closure['root']==last.hex();before=c.call(gc,'scale-count')['result'];assert before['counts']['cas_records']==2000000 and before['counts']['cas_edges']==999999
kept=c.call(gc,'logical-gc')['result'];assert kept['marked']==1000000 and kept['removed']==1000000;kept_row=c.rows[-1];mid=c.call(gc,'scale-count')['result'];assert mid['counts']['cas_records']==1000000 and mid['counts']['cas_edges']==999999
# Full independent record/edge proof for the retained million-node closure.
catalog=verify_catalog(gc);assert catalog==dict(records=1000000,edges=999999,bindings=1)
c.call(gc,'relocate');c.call(gc,'gc');c.call(gc,'unbind',context=closure['context'],label=closure['label']);released=c.call(gc,'logical-gc')['result'];assert released['removed']==1000000 and released['marked']==0;released_row=c.rows[-1];empty=c.call(gc,'scale-count')['result'];assert empty['counts']['cas_records']==empty['counts']['cas_edges']==0
summary=dict(status='pass',host=a.host,version='sc2',graphs=graphs,main_counts=counts,closure=closure,gc=dict(kept=kept,released=released,retained_catalog=catalog,keep_rss=kept_row['os_peak_rss_bytes_at_completion'],release_rss=released_row['os_peak_rss_bytes_at_completion'],keep_native_ns=kept_row['value']['native_ns'],release_native_ns=released_row['value']['native_ns']),calls=len(c.rows));save(c.out/'summary.json',summary);print('pass million demand/closure/sweep')
