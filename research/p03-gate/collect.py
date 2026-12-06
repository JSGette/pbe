"""Publish replayable receipts/sources; large stores and binaries stay on SSD."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
p.add_argument('--host', required=True)
a = p.parse_args()
base = Path(a.root)
here = Path(__file__).parent
out = here / 'evidence'
out.mkdir(exist_ok=True)
target = out / f'{a.host}.zip'
assert not target.exists()
for folder in ['p03-gate-diagnostic','p03-gate-qualification2','p03-gate-comparison','correctness-pg1','p03-lifetime-pg1']:
    assert json.loads((base / folder / 'result.json').read_text())['status'] == 'pass'
versions = ['v9','pg0','pg1','pgq0b','pgq1a']
binaries = {}
for v in versions:
    b = json.loads((base / f'build-{v}/build.json').read_text())['binary']
    assert hashlib.sha256(Path(b['path']).read_bytes()).hexdigest() == b['sha256']
    binaries[v] = b['sha256']
files = []
for path in sorted(base.iterdir()):
    if path.name.startswith('p03-gate-') or path.name in ['correctness-pg1','p03-lifetime-pg1','build-pgq0','build-pgq0a','build-pgq1'] + ['build-'+v for v in versions]:
        if path.is_file() and path.suffix == '.json':
            files.append(path)
        elif path.is_dir():
            files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
sources = [(p.relative_to(base).as_posix(),p) for p in sorted(files)]
sources.extend(('support/'+p.name,p) for p in sorted(here.iterdir()) if p.is_file() and p.suffix in ['.py','.rs','.md'])
sources.extend(('support/g2suite/'+name,here.parent/'g2suite'/name) for name in ['build.py','runner.py','correctness.py','p03_lifetime.py'])
manifest = {}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for name,path in sources:
        data = path.read_bytes()
        assert name not in manifest
        manifest[name] = dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        info = zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info,data)
receipt = dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,
               archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,
               scope='48 diagnostics; 96 boundary cases; pg1 correctness/lifetime; 96 full-read observations and 120 lifecycle operations. Actual100M stores/binaries retained on SSD.')
(out / f'{a.host}-manifest.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in receipt.items() if k != 'files'}))
