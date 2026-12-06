"""Create-only archives: sources, receipts and failures; stores remain on SSD."""
import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);here=Path(__file__).parent
out=here/'evidence';out.mkdir(exist_ok=True);target=out/f'{a.host}.zip';assert not target.exists()
for part in ['proof','composition','cancel','bench']:assert json.loads((base/f'budget-{a.host}-{part}-b4'/'summary.json').read_text())['status']=='pass'
sources=[];binaries={}
for folder in sorted(base.iterdir()):
    if folder.is_dir() and (folder.name.startswith('budget-'+a.host+'-') or folder.name in ['build-b1','build-b2','build-b3','build-b4','build-c3']):
        sources.extend((p.relative_to(base).as_posix(),p) for p in sorted(folder.rglob('*')) if p.is_file() and p.suffix in ['.json','.jsonl','.txt','.rs','.py','.toml','.lock','.md'] and 'target' not in p.parts)
        if folder.name.startswith('build-'):
            v=json.loads((folder/'build.json').read_text());binary=v['binary'];assert hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest()==binary['sha256'];binaries[folder.name]=binary['sha256']
sources.extend(('support/budget/'+p.name,p) for p in sorted(here.iterdir()) if p.is_file() and p.suffix in ['.py','.rs','.md'])
for family,names in [('g2suite',['build.py','runner.py']),('composition',['common.py','proof.py']),('slice',['measure.py'])]:sources.extend(('support/'+family+'/'+name,here.parent/family/name) for name in names)
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for name,p in sources:
        data=p.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
v=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,final_version='b4',scope='finite shared-budget composition; prior candidates retained; not full G2/M0')
(out/f'{a.host}-manifest.json').write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in v.items() if k!='files'}))
