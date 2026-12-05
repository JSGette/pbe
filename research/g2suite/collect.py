"""Archive immutable receipts and candidate sources; exclude generated databases/binaries."""
import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--final',action='store_true');a=p.parse_args()
base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True)
stem=a.host+('-final' if a.final else '');destination=out/(stem+'.zip');assert not destination.exists()
manifest={};included=[]
for directory in sorted(base.iterdir()):
    if not directory.is_dir() or not (directory.name.startswith(('build-','correctness-','p03-','p04-','p05-','bootstrap-receipts')) or directory.name in ['scale-v2','bootstrap']):continue
    for path in sorted(directory.rglob('*')):
        if path.suffix not in ['.json','.jsonl','.txt','.rs','.c','.py','.md','.toml','.lock','.gz'] or not path.is_file():continue
        if any(part in ['target','index.rocks','.git'] for part in path.relative_to(directory).parts):continue
        if path.name=='gc.lock':continue
        included.append(path)
with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9)as z:
    for path in included:
        data=path.read_bytes();name=path.relative_to(base).as_posix();manifest[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        info=zipfile.ZipInfo(name,date_time=(2026,12,5,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
result={'host':a.host,'source_root':str(base),'files':manifest,'archive':destination.name,'archive_bytes':destination.stat().st_size,'archive_sha256':hashlib.sha256(destination.read_bytes()).hexdigest(),'scope':'receipts, protocols, source snapshots and compressed syscall traces; generated DBs/packs, executables, toolchains and caches excluded'}
(out/(stem+'-manifest.json')).write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='files'}));print('files',len(manifest))
