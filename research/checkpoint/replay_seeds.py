"""Generate the five compatible n6a seeds in a fresh replay root."""
import argparse,json,sqlite3
from pathlib import Path
from cpcommon import Campaign,save,sha
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'namespace-layout-{a.host}-comparison';out.mkdir(exist_ok=False)
c=Campaign(base,'n6a',f'checkpoint-{a.host}-replay-seeds',a.host);seeds={}
for group,n in [('scale',10000),('scale',1000000),('scale',10000000),('depth',1024),('ladder-unique',1024)]:
    key=f'n6a-{group}-{n}';path=out/('seed-'+key);c.ns(path,'init',quota=4<<30)
    cfg={'count':n} if group=='scale' else {'depth':n}
    if group=='ladder-unique':cfg.update(ladder=True,unique=True)
    s=c.ns(path,'seed',head='main',**cfg);db=sqlite3.connect(path/'index.db');records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];db.close()
    fs={p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
    seeds[key]=dict(path=str(path),snapshot=s['snapshot'],root=s['root'],inventory=dict(records=records,files=fs,total=sum(fs.values()),pack_bytes=sum(v for k,v in fs.items() if k.startswith('pack-'))),hashes={p.name:sha(p) for p in path.iterdir() if p.is_file()});save(out/'seeds.json',seeds);print(key,flush=True)
print('Benchmark validates hashes and performs full independent seed audits before timings.')
