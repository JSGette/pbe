"""Frozen same-format matrix; reuse clone/head/value/full-audit runner."""
from pathlib import Path
BASE=Path(__file__).parent.parent/'namespace-refs/benchmark.py';source=BASE.read_text()
def change(old,new):
 global source
 assert source.count(old)==1,old;source=source.replace(old,new)
change('from refscommon import Campaign,save,sha','from prefixcommon import Campaign,save,sha')
change('from refmodel import model','from prefixcommon import model')
change("versions=['n6a','n8b','n9a']","versions=['n10a','n10p','n11a','n11p']")
change("base/f'namespace-refs-{a.host}-{v}-qualification/complete.json'","base/f\"{'namespace-decode' if v.startswith('n10') else 'namespace-prefix'}-{a.host}-{v}-qualification/complete.json\"")
change("out=base/f'namespace-refs-{a.host}-comparison'","out=base/f'namespace-prefix-{a.host}-final-comparison'")
change("f'namespace-refs-{a.host}-{v}-benchmark'","f'namespace-prefix-{a.host}-{v}-final-benchmark'")
change("groups=[(g,n) for g in ['ladder-shared','ladder-unique'] for n in [64,512,1024]]+[('depth',1024)]+[('scale',n) for n in [10000,1000000,10000000]]+[('flat-unique',10000)]","groups=[('ladder-shared',1024),('ladder-unique',1024),('flat-unique',10000),('scale',1000000)]")
change("previous_path=base/f'namespace-layout-{a.host}-comparison/seeds.json'","previous_path=base/f'namespace-refs-{a.host}-comparison/seeds.json'")
change("entry=models['n6a'].entry","entry=models['n10a'].entry")
change('for group,n in groups:\n    for v in versions:',"for group,n in groups:\n    for v in ['n10a']:")
change('old=previous.get(key)',"old=previous.get(key.replace('n10a-','n9a-',1))")
change("seed=seeds[f'{v}-{group}-{n}']","seed=seeds[f'n10a-{group}-{n}']")
source=source.replace('order=versions[block%3:]+versions[:block%3]','order=versions[block%len(versions):]+versions[:block%len(versions)]')
i=source.index('for block in range(30):');source=source[:i]+"""
for block in range(30):
    order=['n10a','n11a'] if block%2==0 else ['n11a','n10a']
    for action,k in [('edit',1),('lookup',0)]:
        for v in order:measure(v,'ladder-unique',1024,k,block,order,'tail',action)
    note('tail-pair-complete',block=block,samples=len(samples))
assert len(samples)==320;save(out/'timing-complete.json',dict(status='pass',samples=len(samples)))
for s in samples:
    if s['study']=='matrix' and s['action']=='edit' and s['block']==4 and(s['group']!='scale' or s['k']==10000):fullcheck(s['version'],Path(s['path']),s['result']['snapshot'],s['group'],s['count'],editset(s['group'],s['count'],s['k']),'final-full-audit')
save(out/'complete.json',dict(status='pass',samples=len(samples),checks=len(checks)))
"""
change('out.mkdir(exist_ok=False)','out.mkdir(exist_ok=False);(out/"adapted-benchmark.py").write_text(ADAPTED_SOURCE,encoding="utf-8",newline="\\n")')
scope={'__name__':'__main__','__file__':str(BASE),'ADAPTED_SOURCE':source};exec(compile(source,str(BASE),'exec'),scope)
