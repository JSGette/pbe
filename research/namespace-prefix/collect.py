import argparse,hashlib,json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=HERE/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists();versions=['n10a','n10p','n11a','n11p'];files=[];binaries={}
for path in sorted(base.iterdir()):
    if path.name.startswith('namespace-prefix-') or path.name in ['build-'+v for v in versions]+[f'namespace-decode-{a.host}-{v}-qualification' for v in ['n10a','n10p']]:
        if path.is_file() and path.suffix=='.json':files.append(path)
        elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
for v in versions:
    b=json.loads((base/f'build-{v}/build.json').read_text())['binary'];assert hashlib.sha256(Path(b['path']).read_bytes()).hexdigest()==b['sha256'];binaries[v]=b['sha256']
val=base/f'namespace-prefix-{a.host}-validator';proof=json.loads((val/'complete.json').read_text());exe=val/('validator.exe' if a.host=='windows' else 'validator');assert hashlib.sha256(exe.read_bytes()).hexdigest()==proof['binary_sha256']
sources=[(p.relative_to(base).as_posix(),p) for p in sorted(files)]
for directory in ['namespace-layout','namespace-refs','namespace-decode']:
    sources.extend(('support/'+directory+'/'+p.name,p) for p in sorted((HERE.parent/directory).glob('*.py')))
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for name,p in sources:
        data=p.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
r=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='320 final samples; new n11 qualification and immutable n10 controls; native path differential and decoder injection proofs; build and harness sources. Physical CAS and binaries remain on SSD.')
(out/(a.host+'-manifest.json')).write_text(json.dumps(r,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in r.items() if k!='files'}));print('files',len(manifest))
