import argparse,json,hashlib,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);target=base/f'namespace-format-{a.host}-preflight.json';assert not target.exists()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
results={}
for version,study,cases,calls in [('n6a','namespace-refs',72,267),('n11a','namespace-prefix',85,306)]:
 build=base/f'build-{version}';b=json.loads((build/'build.json').read_text());q=base/f'{study}-{a.host}-{version}-qualification';done=json.loads((q/'complete.json').read_text());provenance=json.loads((q/'provenance.json').read_text())
 assert b['status']=='pass' and done==dict(status='pass',cases=cases,calls=calls)
 assert sha(Path(b['binary']['path']))==b['binary']['sha256']==provenance['binary_sha256']
 assert all(sha(build/'source'/name)==digest for name,digest in b['sources'].items())
 assert b['environment']['RUSTFLAGS']=='-C target-cpu=native'
 assert b['environment']['CFLAGS']==('/O2 /Ob3 /arch:AVX2' if a.host=='windows' else '-O3 -march=native -mtune=native')
 cargo=(build/'source/Cargo.toml').read_text();assert all(x in cargo for x in ['opt-level = 3','lto = "fat"','codegen-units = 1','panic = "abort"','incremental = false'])
 results[version]=dict(binary_sha256=b['binary']['sha256'],build_sha256=sha(build/'build.json'),source_files=len(b['sources']),qualification_path=str(q),qualification_sha256=sha(q/'qualification.json'),qualification_complete=done)
value=dict(status='pass',host=a.host,versions=results,free_bytes=shutil.disk_usage(base).free)
assert value['free_bytes']>20*2**30
target.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n');print(json.dumps(value))
