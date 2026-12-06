import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists();files=[];binaries={}
for path in sorted(base.iterdir()):
    if path.name.startswith('namespace-opt-') or path.name in ['build-n3','build-n4','build-n5']:
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
for version in ['n3','n4','n5']:
    build=json.loads((base/f'build-{version}/build.json').read_text());binary=build['binary'];actual=hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest();assert actual==binary['sha256'];binaries[version]=actual
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for path in sorted(files):
        name=path.relative_to(base).as_posix();data=path.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
record=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='n3/n4/n5 source/builds; both candidate qualifications; 240 fresh-clone paired samples; full seed/final-entry/catalogue audits; exact controls and ACK receipts. Packs/SQLite/binaries stay on SSD and are reproducible, not embedded.')
(out/(a.host+'-manifest.json')).write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in record.items() if k!='files'}));print('files',len(manifest))
