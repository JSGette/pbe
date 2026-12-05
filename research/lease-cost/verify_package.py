"""Validate authored files and supplementary build/archive receipts offline."""
import argparse,ast,hashlib,json,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8'))
p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
out=Path(a.output);assert not out.exists();checks=0
def require(value):
    global checks
    assert value;checks+=1
for path in HERE.glob('*.py'):
    ast.parse(path.read_text(encoding='utf-8'),filename=str(path));require(b'\r' not in path.read_bytes())
docs=[ROOT/'README.md',ROOT/'docs/architecture/RFC-001.md',ROOT/'research/REPORT.md',ROOT/'research/M0-GATES.md',*HERE.glob('*.md')]
for path in docs:
    require(b'\r' not in path.read_bytes())
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
        if target.startswith(('https:','http:','#')):continue
        require((path.parent/target.split('#',1)[0]).exists())
for host in ('windows','wsl'):
    folder=HERE/f'results/{host}-build-v1';build=load(folder/'build.json')
    require([c['name'] for c in build['commands']]==['version','build'])
    for c in build['commands']:
        require(c['exit_code']==0)
        for stream in ('stdout','stderr'):require(sha(folder/(c['name']+'.'+stream+'.txt'))==c[stream+'_sha256'])
    require('rustc 1.94.0' in (folder/'version.stdout.txt').read_text(encoding='utf-8'))
    require(build['environment']['RUSTFLAGS']=='-C target-cpu=native')
    inp=load(HERE/f'results/{host}-inputs.json');require(inp['status']=='pass' and inp['instrumentation_reversible'])
    require(inp['verifier_sha256']==sha(HERE/'verify_inputs.py'))
    require(inp['binary']==build['binary']);require(all(x['unchanged'] for x in inp['inputs']))
    matrix=load(HERE/f'results/{host}-matrix-v1/result.json')
    require(matrix['sources']['research/lease-cost/PROTOCOL.md']==sha(HERE/'PROTOCOL.md'))
for row in load(HERE/'results/archive.json')['copies']:
    folder=ROOT/row['destination']
    require({p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}==row['files'])
for name in ('wsl-small-trace-v1','wsl-small-trace-v2','wsl-large-trace-v1'):
    folder=HERE/'results'/name;value=load(folder/'result.json')
    require(sha(folder/'strace-version.txt')==value['strace_version_sha256'])
unchanged=['research/native/src/slice/store.rs','research/native/Cargo.toml','research/native/Cargo.lock']
r=subprocess.run(['git','diff','--exit-code','HEAD','--',*unchanged],cwd=ROOT,capture_output=True,text=True);require(r.returncode==0)
paths=['README.md','docs/architecture/RFC-001.md','research/REPORT.md','research/M0-GATES.md','research/lease-cost/*.py','research/lease-cost/*.md','research/native/src/bin/pbe-lease-cost.rs']
r=subprocess.run(['git','diff','--check','--',*paths],cwd=ROOT,capture_output=True,text=True);require(r.returncode==0)
files=[p for p in HERE.rglob('*') if p.is_file()];require(max(p.stat().st_size for p in files)<50*2**20)
value={'status':'pass','checks':checks,'script_sha256':sha(Path(__file__)),
       'files_before_package_receipt':len(files),'bytes_before_package_receipt':sum(p.stat().st_size for p in files),
       'unchanged_engine_files':unchanged,'scope':'authored syntax/links, build logs and archive bytes; no new benchmark'}
out.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n');print(json.dumps(value))
