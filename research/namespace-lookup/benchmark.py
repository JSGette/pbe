"""Frozen same-format candidate; reuse audited seed/edit/clone/full-tree runner."""
from pathlib import Path
BASE=Path(__file__).parent.parent/'namespace-refs/benchmark.py';source=BASE.read_text()
def change(old,new):
 global source
 assert source.count(old)==1,old;source=source.replace(old,new)
change('from refscommon import Campaign,save,sha','from lookupcommon import Campaign,save,sha')
change('from refmodel import model','from lookupcommon import model')
change("versions=['n6a','n8b','n9a']","versions=['n6a','n11a','n12a']")
change("base/f'namespace-refs-{a.host}-{v}-qualification/complete.json'","base/f\"{'namespace-refs' if v=='n6a' else 'namespace-prefix' if v=='n11a' else 'namespace-lookup'}-{a.host}-{v}-qualification/complete.json\"")
change("out=base/f'namespace-refs-{a.host}-comparison'","out=base/f'namespace-lookup-{a.host}-comparison'")
change("f'namespace-refs-{a.host}-{v}-benchmark'","f'namespace-lookup-{a.host}-{v}-benchmark'")
change("groups=[(g,n) for g in ['ladder-shared','ladder-unique'] for n in [64,512,1024]]+[('depth',1024)]+[('scale',n) for n in [10000,1000000,10000000]]+[('flat-unique',10000)]","groups=[('flat-unique',10000),('scale',10000),('scale',1000000),('ladder-shared',1024),('ladder-unique',1024)]")
change("previous_path=base/f'namespace-layout-{a.host}-comparison/seeds.json'","previous_path=base/f'namespace-format-{a.host}-comparison/seeds.json'")
change('old=previous.get(key)',"old=previous.get(key.replace('n12a-','n11a-',1))")
change('for block in range(5):','for block in range(20):')
change("for k in ([1,100,10000] if group=='scale' else [1]):","for k in [1]:")
i=source.index('for block in range(30):');source=source[:i]+"""
assert len(samples)==600;save(out/'timing-complete.json',dict(status='pass',samples=len(samples)))
for s in samples:
    if s['action']=='edit' and s['block']==19:fullcheck(s['version'],Path(s['path']),s['result']['snapshot'],s['group'],s['count'],editset(s['group'],s['count'],s['k']),'final-full-audit')
for group,n in groups:
    for action,k in [('edit',1),('lookup',0)]:assert roots[action,'n11a',group,n,k]==roots[action,'n12a',group,n,k]
save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks),same_format_roots_and_counters=True))
"""
change('out.mkdir(exist_ok=False)','out.mkdir(exist_ok=False);(out/"adapted-benchmark.py").write_text(ADAPTED_SOURCE,encoding="utf-8",newline="\\n")')
scope={'__name__':'__main__','__file__':str(BASE),'ADAPTED_SOURCE':source};exec(compile(source,str(BASE),'exec'),scope)
