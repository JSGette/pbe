import argparse, hashlib, json, zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists();files=[]
for path in sorted(base.iterdir()):
    if path.name.startswith('capture-') or path.name in ['build-s1','build-s2','build-s3']:
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
manifest={};binary_hashes={}
for version in ['s1','s2','s3']:
    build=json.loads((base/f'build-{version}/build.json').read_text(encoding='utf-8'))
    actual=hashlib.sha256(Path(build['binary']['path']).read_bytes()).hexdigest()
    assert actual==build['binary']['sha256'];binary_hashes[version]=actual
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for path in sorted(files):
        name=path.relative_to(base).as_posix();data=path.read_bytes();assert name not in manifest
        manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
record=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binary_hashes,scope='s1/s2/s3 sources/builds, failed argv runs, depth negative/fix controls, source proof/bounds, action/numeric regressions, s2 serial matrix and s3 paired benchmarks; exact harness/control files retained; DB/packs/binaries reproducible on SSD')
(out/(a.host+'-manifest.json')).write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in record.items() if k!='files'}));print('files',len(manifest))
