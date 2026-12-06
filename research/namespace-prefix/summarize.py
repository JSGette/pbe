import argparse,importlib.util,json,statistics
from collections import defaultdict
from pathlib import Path
from prefixcommon import save
HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('reference_summary',HERE.parent/'namespace-refs/summarize.py');ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--pilot',action='store_true');a=p.parse_args();base=Path(a.root);stage='pilot' if a.pilot else 'final';out=base/f'namespace-prefix-{a.host}-{stage}-comparison'
done=json.loads((out/'complete.json').read_text());samples=json.loads((out/'samples.json').read_text());assert done['samples']==len(samples)==(20 if a.pilot else 320)
assert not a.pilot;versions=['n10a','n10p','n11a','n11p'];rows={v:json.loads((base/f'namespace-prefix-{a.host}-{v}-{stage}-benchmark/rows.json').read_text()) for v in versions}
groups=defaultdict(list)
for s in samples:groups[tuple(s[k] for k in ['study','action','version','group','count','k'])].append(s)
result=[]
for key,ss in sorted(groups.items()):
    rr=[rows[s['version']][s['row']] for s in ss];result.append(dict(zip(['study','action','version','group','count','k'],key),samples=len(ss),metrics=ref.metrics(ss,rr)))
summary=dict(host=a.host,stage=stage,samples=len(samples),groups=result,seeds=json.loads((out/'seeds.json').read_text()),checks=json.loads((out/'checks.json').read_text()),binary_hashes={v:json.loads((base/f'build-{v}/build.json').read_text())['binary']['sha256'] for v in versions})
save(out/'summary.json',summary);save(HERE/f'{a.host}-{stage}-summary.json',summary);print(json.dumps(dict(host=a.host,stage=stage,samples=len(samples),groups=len(result),gate=summary.get('candidate_gate'))))
