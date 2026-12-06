import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);here=Path(__file__).parent;out=here/'evidence';out.mkdir(exist_ok=True);target=out/f'{a.host}.zip';assert not target.exists()
for part in ['proof','composition','campaign','large']:assert json.loads((base/f'cas-scale-{a.host}-{part}-sc2'/'summary.json').read_text())['status']=='pass'
files=[];binaries={}
for folder in sorted(base.iterdir()):
    if folder.is_dir() and (folder.name.startswith('cas-scale-'+a.host+'-') or folder.name in ['build-b4','build-sc1','build-sc2'] or a.host=='windows' and folder.name=='cas-scale-corpus-sc2'):
        for path in sorted(folder.rglob('*')):
            if path.is_file() and 'target' not in path.parts and (path.suffix in ['.py','.rs','.md','.json','.jsonl','.txt','.toml','.lock','.queries'] or path.name.startswith('queries-') and path.suffix=='.bin'):files.append((path.relative_to(base).as_posix(),path))
        if folder.name.startswith('build-') and (folder/'build.json').exists():
            b=json.loads((folder/'build.json').read_text())
            if b['status']=='pass':
                v=b['binary'];assert hashlib.sha256(Path(v['path']).read_bytes()).hexdigest()==v['sha256'];binaries[folder.name]=v['sha256']
for family,names in [('g2suite',['build.py','runner.py']),('composition',['common.py','proof.py']),('slice',['measure.py']),('budget',['proof.py'])]:files.extend(('support/'+family+'/'+name,here.parent/family/name) for name in names)
files.extend(('support/cas-scale/'+p.name,p) for p in sorted(here.iterdir()) if p.is_file() and p.suffix in ['.py','.rs','.md'])
manifest={}
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for name,p in files:
        data=p.read_bytes();assert name not in manifest;manifest[name]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest());info=zipfile.ZipInfo(name,date_time=(2026,12,6,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
v=dict(host=a.host,archive=target.name,archive_bytes=target.stat().st_size,archive_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),files=manifest,binary_hashes=binaries,scope='actual CAS256 1M/10M/100M, million demanded graphs and separate million closure/sweep; large stores/corpus remain on SSD')
(out/f'{a.host}-manifest.json').write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in v.items() if k!='files'}))
