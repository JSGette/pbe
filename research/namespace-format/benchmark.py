"""Frozen broad n6a/n11a comparison with unchanged semantic oracle runner."""
from pathlib import Path
BASE=Path(__file__).parent.parent/'namespace-refs/benchmark.py';source=BASE.read_text()
def change(old,new):
 global source
 assert source.count(old)==1,old;source=source.replace(old,new)
change('from refscommon import Campaign,save,sha','from formatcommon import Campaign,save,sha')
change('from refmodel import model','from formatcommon import model')
change("versions=['n6a','n8b','n9a']","versions=['n6a','n11a'];assert json.loads((base/f'namespace-format-{a.host}-preflight.json').read_text())['status']=='pass'")
change("base/f'namespace-refs-{a.host}-{v}-qualification/complete.json'","base/f\"{'namespace-refs' if v=='n6a' else 'namespace-prefix'}-{a.host}-{v}-qualification/complete.json\"")
change("out=base/f'namespace-refs-{a.host}-comparison'","out=base/f'namespace-format-{a.host}-comparison'")
change("f'namespace-refs-{a.host}-{v}-benchmark'","f'namespace-format-{a.host}-{v}-benchmark'")
change("previous_path=base/f'namespace-layout-{a.host}-comparison/seeds.json'","previous_path=base/f'namespace-refs-{a.host}-comparison/seeds.json'")
change("old=previous.get(key)","old=previous.get(key.replace('n11a-','n9a-',1))")
source=source.replace('order=versions[block%3:]+versions[:block%3]','order=versions[block%2:]+versions[:block%2]')
change("    for v in order:measure(v,'ladder-unique',1024,1,block,order,'tail','edit')","    for action,k in [('edit',1),('lookup',0)]:\n        for v in order:measure(v,'ladder-unique',1024,k,block,order,'tail',action)")
change("note('tail-triple-complete'","note('tail-pair-complete'")
change('assert len(samples)==510','assert len(samples)==400')
change('out.mkdir(exist_ok=False)','out.mkdir(exist_ok=False);(out/"adapted-benchmark.py").write_text(ADAPTED_SOURCE,encoding="utf-8",newline="\\n")')
scope={'__name__':'__main__','__file__':str(BASE),'ADAPTED_SOURCE':source};exec(compile(source,str(BASE),'exec'),scope)
