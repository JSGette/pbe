"""Combine self-contained archived host results without access to local CAS paths."""
import argparse,json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--evidence',default=str(HERE/'evidence'));p.add_argument('--output',default=str(HERE/'summary.json'));p.add_argument('--check',action='store_true');a=p.parse_args()
value=dict(schema='namespace-study/1',hosts={},catalog_audits={})
for host in ['windows','wsl']:
    with zipfile.ZipFile(Path(a.evidence)/(host+'.zip')) as z:
        value['hosts'][host]=json.loads(z.read(f'namespace-{host}-summary.json'))
        value['catalog_audits'][host]=json.loads(z.read(f'namespace-{host}-catalog-audit.json'))
    assert value['hosts'][host]['samples']==1591 and value['hosts'][host]['qualification']['cases']==42
dest=Path(a.output)
if a.check:assert json.loads(dest.read_text(encoding='utf-8'))==value
else:
    with dest.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,indent=2)
print(json.dumps({host:dict(samples=v['samples'],calls=v['calls'],groups=len(v['groups'])) for host,v in value['hosts'].items()}))
