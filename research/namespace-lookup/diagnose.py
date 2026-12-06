"""Frozen diagnostic using existing qualified binaries and exact old seeds."""
import argparse,json,os,shutil,statistics,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'namespace-prefix'))
from prefixcommon import Campaign,save,sha,refmodel
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root)
out=base/f'namespace-lookup-{a.host}-diagnostic';out.mkdir()
shutil.copy2(__file__,out/'diagnose.py');shutil.copy2(HERE/'PROTOCOL.md',out/'PROTOCOL.md')
versions=['n6a','n11a','n11p'];groups=[('flat-unique',10000),('scale',10000),('ladder-shared',1024),('ladder-unique',1024)]
seeds=json.loads((base/f'namespace-format-{a.host}-comparison/seeds.json').read_text())
cs={v:Campaign(base,v,f'namespace-lookup-{a.host}-{v}-diagnostic',a.host) for v in versions}
proof={}
for v in versions:
 build=json.loads((base/f'build-{v}/build.json').read_text());assert build['status']=='pass' and build['binary']['sha256']==sha(cs[v].binary)
 proof[v]=dict(binary_sha256=sha(cs[v].binary),build_sha256=sha(base/f'build-{v}/build.json'))
 for group,n in groups:
  key=f'{"n11a" if v=="n11p" else v}-{group}-{n}';seed=seeds[key];src=Path(seed['path'])
  assert {p.name:sha(p) for p in src.iterdir() if p.is_file()}==seed['hashes']
save(out/'provenance.json',proof);samples=[]
for block in range(5):
 order=versions[block%3:]+versions[:block%3]
 for group,n in groups:
  for v in order:
   seed=seeds[f'{"n11a" if v=="n11p" else v}-{group}-{n}'];dest=cs[v].out/f'cas-{group}-{block}';shutil.copytree(seed['path'],dest)
   for f in dest.iterdir():
    if f.is_file():
     with f.open('r+b') as handle:os.fsync(handle.fileno())
   before={p.name:p.stat().st_size for p in dest.iterdir() if p.is_file()}
   if group=='flat-unique':key=f'u{n-1:05}';data=f'unique-{n-1}'
   elif group=='scale':key=f'f{n-1:08}';data='7\n'
   else:key='/'.join(['d']*(n-1))+'/f';data=f'ladder-{n-1 if group.endswith("unique") else (n-1)%4}'
   result=cs[v].ns(dest,'lookup',snapshot=seed['snapshot'],key=key)
   assert result['value']['entry']==refmodel.entry(key,data)
   assert before=={p.name:p.stat().st_size for p in dest.iterdir() if p.is_file()}
   row=cs[v].rows[-1];samples.append(dict(version=v,group=group,block=block,row=len(cs[v].rows)-1,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],result=row['value']['result']))
   save(out/'samples.json',samples)
 print(json.dumps(dict(block=block,samples=len(samples))),flush=True)
summary=[]
for group,n in groups:
 for v in versions:
  rows=[r for r in samples if r['version']==v and r['group']==group]
  summary.append(dict(group=group,version=v,median_ms=statistics.median(r['native_ns'] for r in rows)/1e6,phases_ms={k:statistics.median(r['result']['phase_trace'][k]['ns'] for r in rows)/1e6 for k in rows[0]['result']['phase_trace']},pack_read_bytes=[r['result']['pack_read_bytes'] for r in rows]))
assert len(samples)==60
save(out/'summary.json',summary);save(out/'complete.json',dict(status='pass',samples=len(samples)));print(json.dumps(summary))
