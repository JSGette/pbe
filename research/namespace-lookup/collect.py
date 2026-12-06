import argparse,hashlib,json,zipfile
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=HERE/'evidence';out.mkdir(exist_ok=True);target=out/(a.host+'.zip');assert not target.exists()
comparison=base/f'namespace-lookup-{a.host}-comparison'
assert json.loads((comparison/'complete.json').read_text())['samples']==600
assert json.loads((comparison/'summary.json').read_text())['samples']==600
versions=['n6a','n11a','n11p','n12a','n12q2']+(['n12q'] if a.host=='windows' else []);files=[];binaries={}
include=['build-'+v for v in versions]+[f'namespace-refs-{a.host}-n6a-qualification',f'namespace-prefix-{a.host}-n11a-qualification']
for path in sorted(base.iterdir()):
 if path.name.startswith('namespace-lookup-') or path.name in include:
  if path.is_file() and path.suffix=='.json':files.append(path)
  elif path.is_dir():files.extend(p for p in path.rglob('*') if p.is_file() and p.suffix in ['.json','.jsonl','.py','.rs','.md','.toml','.lock','.txt'] and 'target' not in p.parts)
for v in versions:
 b=json.loads((base/f'build-{v}/build.json').read_text())['binary'];assert hashlib.sha256(Path(b['path']).read_bytes()).hexdigest()==b['sha256'];binaries[v]=b['sha256']
sources=[(p.relative_to(base).as_posix(),p) for p in sorted(files)]
for directory in ['namespace-layout','namespace-refs','namespace-decode','namespace-prefix','namespace-format']:
 sources.extend(('support/'+directory+'/'+p.name,p) for p in sorted((HERE.parent/directory).glob('*.py')))
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for name,p in sources:
  data=p.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
r=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='60 diagnostic and 600 final samples; new n12 qualification, immutable controls, native decoder differential, full-tree audit receipts and failed pre-timing attempts. Physical CAS and binaries remain on SSD.')
(out/(a.host+'-manifest.json')).write_text(json.dumps(r,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in r.items() if k!='files'}));print('files',len(manifest))
