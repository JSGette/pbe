import argparse,importlib.util,json,statistics
from collections import defaultdict
from pathlib import Path
from decodecommon import save
HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('reference_summary',HERE.parent/'namespace-refs/summarize.py');ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--pilot',action='store_true');a=p.parse_args();base=Path(a.root);stage='pilot' if a.pilot else 'final';out=base/f'namespace-decode-{a.host}-{stage}-comparison'
done=json.loads((out/'complete.json').read_text());samples=json.loads((out/'samples.json').read_text());assert done['samples']==len(samples)==(20 if a.pilot else 320)
versions=['n9a','n9p'] if a.pilot else ['n9a','n9p','n10a','n10p'];rows={v:json.loads((base/f'namespace-decode-{a.host}-{v}-{stage}-benchmark/rows.json').read_text()) for v in versions}
groups=defaultdict(list)
for s in samples:groups[tuple(s[k] for k in ['study','action','version','group','count','k'])].append(s)
result=[]
for key,ss in sorted(groups.items()):
    rr=[rows[s['version']][s['row']] for s in ss];result.append(dict(zip(['study','action','version','group','count','k'],key),samples=len(ss),metrics=ref.metrics(ss,rr)))
summary=dict(host=a.host,stage=stage,samples=len(samples),groups=result,seeds=json.loads((out/'seeds.json').read_text()),checks=json.loads((out/'checks.json').read_text()),binary_hashes={v:json.loads((base/f'build-{v}/build.json').read_text())['binary']['sha256'] for v in versions})
if a.pilot:
    ss=[s for s in samples if s['version']=='n9p' and s['action']=='lookup'];path=statistics.median(s['phase_trace']['path_validation']['ns'] for s in ss);canonical=statistics.median(s['phase_trace']['decode_canonical']['ns'] for s in ss);native=statistics.median(s['native_ns'] for s in ss)
    summary['candidate_gate']=dict(path_over_canonical=path/canonical,path_over_native=path/native,proceed=path/canonical>=.5 and path/native>=.3)
save(out/'summary.json',summary);save(HERE/f'{a.host}-{stage}-summary.json',summary);print(json.dumps(dict(host=a.host,stage=stage,samples=len(samples),groups=len(result),gate=summary.get('candidate_gate'))))
