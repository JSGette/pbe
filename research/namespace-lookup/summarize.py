import argparse,json,sys
from collections import defaultdict
from pathlib import Path
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE.parent/'namespace-format'))
from summarize import metrics
from lookupcommon import save
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=base/f'namespace-lookup-{a.host}-comparison'
assert json.loads((out/'complete.json').read_text())['samples']==600
samples=json.loads((out/'samples.json').read_text());versions=['n6a','n11a','n12a'];rows={v:json.loads((base/f'namespace-lookup-{a.host}-{v}-benchmark/rows.json').read_text()) for v in versions};groups=defaultdict(list);seeds=json.loads((out/'seeds.json').read_text())
for s in samples:groups[s['action'],s['version'],s['group'],s['count'],s['k']].append(s)
result=[]
for (action,v,g,n,k),ss in sorted(groups.items()):
 assert len(ss)==20 and {s['block'] for s in ss}==set(range(20));rr=[rows[v][s['row']] for s in ss];assert all(r['value']['result']['result']==s['result'] for s,r in zip(ss,rr))
 result.append(dict(study='matrix',action=action,version=v,group=g,count=n,k=k,samples=20,metrics=metrics(ss,rr),snapshot=ss[0]['result']['snapshot'] if action=='edit' else seeds[f'{v}-{g}-{n}']['snapshot']))
qual={v:json.loads((base/f"{'namespace-refs' if v=='n6a' else 'namespace-prefix' if v=='n11a' else 'namespace-lookup'}-{a.host}-{v}-qualification/complete.json").read_text()) for v in versions}
value=dict(host=a.host,status='pass',samples=len(samples),qualification=qual,groups=result,seeds=seeds,checks=json.loads((out/'checks.json').read_text()),binary_hashes={v:json.loads((base/f'build-{v}/build.json').read_text())['binary']['sha256'] for v in versions})
save(out/'summary.json',value);save(HERE/(a.host+'-summary.json'),value);print(json.dumps(dict(host=a.host,groups=len(result),samples=len(samples),qualification=qual)))
