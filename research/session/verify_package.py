"""Final authored-file, archival and measured/current-source checks."""
import argparse,ast,hashlib,json,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
checks=0
def require(v):
    global checks
    assert v;checks+=1
p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output);require(not out.exists())
for path in HERE.glob('*.py'):ast.parse(path.read_text(encoding='utf-8'));require(b'\r' not in path.read_bytes())
docs=[ROOT/'README.md',ROOT/'docs/architecture/RFC-001.md',ROOT/'research/REPORT.md',ROOT/'research/M0-GATES.md',*HERE.glob('*.md')]
for path in docs:
    require(b'\r' not in path.read_bytes())
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
        if not target.startswith(('https:','http:','#')):require((path.parent/target.split('#',1)[0]).exists())
for row in load(HERE/'results/archive.json')['copies']:
    folder=ROOT/row['destination'];require({p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}==row['files'])
for host in ('windows','wsl'):
    inp=load(HERE/f'results/{host}-inputs.json');require(inp['status']=='pass');require(inp['verifier_sha256']==sha(HERE/'verify_inputs.py'))
    require(all(x['unchanged'] for x in inp['inputs']))
    build=load(HERE/f'results/{host}-build-v2/build.json');require(build['binary']==inp['binary'])
    for path in inp['sources_current_equal_compiled']:require(sha(ROOT/path)==build['sources'][path])
    failed=load(HERE/f'results/{host}-build-v1/build.json');require(failed['commands'][-1]['exit_code']==101)
    for c in failed['commands']:
        for stream in ('stdout','stderr'):require(sha(HERE/f'results/{host}-build-v1'/(c['name']+'.'+stream+'.txt'))==c[stream+'_sha256'])
    matrix=load(HERE/f'results/{host}-matrix-v1/result.json');h=matrix['sources']['research/session/run.py'];old=(HERE/f'results/{host}-matrix-v1/sources'/h/'run.py').read_text(encoding='utf-8');new=(HERE/'run.py').read_text(encoding='utf-8')
    require(old[old.index('for shape,suffix'):]==new[new.index('for shape,suffix'):])
summary=load(HERE/'results/summary.json');require(summary['status']=='pass' and summary['verifier_sha256']==sha(HERE/'verify.py'))
require(sum(x['responses'] for x in summary['matrices'])==44440)
r=subprocess.run(['git','diff','--exit-code','HEAD','--','research/native/src/slice/store.rs','research/native/Cargo.toml','research/native/Cargo.lock'],cwd=ROOT,capture_output=True,text=True);require(r.returncode==0)
paths=['README.md','docs/architecture/RFC-001.md','research/REPORT.md','research/M0-GATES.md','research/session/*.py','research/session/*.rs','research/session/*.md','research/native/src/bin/pbe-session.rs']
r=subprocess.run(['git','diff','--check','--',*paths],cwd=ROOT,capture_output=True,text=True);require(r.returncode==0)
files=[p for p in HERE.rglob('*') if p.is_file()];require(max(p.stat().st_size for p in files)<50*2**20)
value={'status':'pass','checks':checks,'script_sha256':sha(Path(__file__)),'files_before_receipt':len(files),'bytes_before_receipt':sum(p.stat().st_size for p in files),'scope':'offline package validation; no new timing'}
out.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n');print(json.dumps(value))
