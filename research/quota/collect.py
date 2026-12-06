"""Freeze all attempts, source snapshots and raw receipts; exclude generated data."""
import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--boundary',action='store_true');a=p.parse_args()
base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True);stem=a.host+('-boundary' if a.boundary else '');target=out/(stem+'.zip');assert not target.exists()
files=[]
for path in sorted(base.iterdir()):
    if path.name.startswith(('quota-boundary-',) if a.boundary else ('quota-','build-q')):
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
files.extend([base/'build-v9/build.json',base/'build-v9/source/src/storage.rs'])
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for path in sorted(files):
        name=path.relative_to(base).as_posix();data=path.read_bytes();assert name not in manifest
        manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
record=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,
            scope='all quota attempts, q1-q4 sources/build receipts, proof and serial benchmark; no DB/pack/executable/toolchain/cache files')
(out/(stem+'-manifest.json')).write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in record.items() if k!='files'}));print('files',len(manifest))
