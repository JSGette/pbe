"""Explicitly reject incompatible namespace domains; no automatic migration."""
import argparse,json,shutil
from pathlib import Path
from layoutcommon import Campaign,save
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root)
seeds=json.loads((base/f'namespace-layout-{a.host}-comparison/seeds.json').read_text());checks=[]
for reader in ['n6a','n7a','n8b']:
    c=Campaign(base,reader,f'namespace-layout-{a.host}-{reader}-format-probe-v2',a.host)
    for writer in ['n6a','n7a','n8b']:
        if writer==reader:continue
        seed=seeds[f'{writer}-scale-10000'];path=c.out/('from-'+writer);shutil.copytree(seed['path'],path)
        r=c.ns(path,'lookup',expect=2,snapshot=seed['snapshot'],key='f00000000');assert r['value']['error']=='invalid namespace snapshot'
        checks.append(dict(reader=reader,writer=writer,exit_code=r['exit_code'],error=r['value']['error']))
save(base/f'namespace-layout-{a.host}-comparison/format-probe.json',dict(status='pass',checks=checks));print(json.dumps(dict(status='pass',rejections=len(checks))))
