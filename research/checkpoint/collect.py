import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists();files=[];binaries={}
versions=['n6a','cp0','cp1','cp2','cp1-failed-missing-rust-path']
for path in sorted(base.iterdir()):
    if path.name.startswith('checkpoint-') or path.name in ['build-'+v for v in versions]:
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
for v in versions:
    receipt=base/f'build-{v}/build.json'
    if not receipt.exists():continue
    b=json.loads(receipt.read_text()).get('binary')
    if b:actual=hashlib.sha256(Path(b['path']).read_bytes()).hexdigest();assert actual==b['sha256'];binaries[v]=actual
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for path in sorted(files):
        name=path.relative_to(base).as_posix();data=path.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
r=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='Final and rejected source/build/qualification receipts; 265 samples, native controls, full semantic audits. Physical packs/SQLite/binaries stay on SSD and are replayable, not embedded.')
(out/(a.host+'-manifest.json')).write_text(json.dumps(r,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in r.items() if k!='files'}));print('files',len(manifest))
