import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=Path(__file__).parent/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists();files=[];binaries={}
for path in sorted(base.iterdir()):
    if path.name.startswith('namespace-') or path.name in ['build-n1','build-n2','build-n3']:
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
for version in ['n1','n2','n3']:
    p=base/f'build-{version}/build.json'
    if not p.exists():continue
    build=json.loads(p.read_text());binary=build.get('binary')
    if binary:
        actual=hashlib.sha256(Path(binary['path']).read_bytes()).hexdigest();assert actual==binary['sha256'];binaries[version]=actual
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for path in sorted(files):
        name=path.relative_to(base).as_posix();data=path.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
record=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='n1 failed compiler and n2 admission where present; n2/n3 native source/builds; qualification; n3 serial scale/history benchmark; independent persisted-entry and catalogue audits; exact harness/control/ACK receipts. DB/packs/binaries reproducible on SSD, not embedded.')
(out/(a.host+'-manifest.json')).write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in record.items() if k!='files'}));print('files',len(manifest))
