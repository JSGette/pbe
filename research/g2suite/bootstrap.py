"""Fetch/build isolated pinned native dependencies, retaining every receipt."""
import argparse,hashlib,json,os,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--fetch-only',action='store_true');p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
base=Path(a.root).resolve();base.mkdir(parents=True,exist_ok=True)
out=base/('bootstrap-receipts' if a.attempt==1 else f'bootstrap-receipts-v{a.attempt}');out.mkdir(exist_ok=False)
project=base/'bootstrap'
if a.attempt==1:
    shutil.copytree(ROOT/'research/g2suite/native',project)
    (project/'src/main.rs').write_text('fn main() { println!("dependency bootstrap"); }\n',encoding='utf-8')
env=dict(os.environ)
if os.name=='nt':
    assert base.drive.upper()=='E:'
    env['CARGO_HOME']=str(base/'cargo')
env.update(CARGO_TARGET_DIR=str(base/'target'),LIBCLANG_PATH=str(base/'tooling/clang/native'),
           RUSTFLAGS='-C target-cpu=native',CFLAGS='/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native',
           CXXFLAGS='/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native',CARGO_BUILD_JOBS='4')
if os.name!='nt':env['BINDGEN_EXTRA_CLANG_ARGS']='-isystem /usr/lib/gcc/x86_64-linux-gnu/13/include'
receipt={'environment':{k:env.get(k) for k in ['CARGO_HOME','CARGO_TARGET_DIR','LIBCLANG_PATH','RUSTFLAGS','CFLAGS','CXXFLAGS','CARGO_BUILD_JOBS','BINDGEN_EXTRA_CLANG_ARGS']},'commands':[]}
commands=[['cargo','fetch','--locked','--manifest-path',str(project/'Cargo.toml')]]
if a.attempt>1:commands=[]
if not a.fetch_only:commands.append(['cargo','build','--locked','--profile','perf','--manifest-path',str(project/'Cargo.toml')])
for i,argv in enumerate(commands):
    start=time.monotonic();r=subprocess.run(argv,env=env,cwd=ROOT,capture_output=True)
    files={}
    for name in ['stdout','stderr']:
        value=getattr(r,name);(out/f'{i}.{name}.txt').write_bytes(value);files[name+'_sha256']=hashlib.sha256(value).hexdigest()
    receipt['commands'].append({'argv':argv,'exit_code':r.returncode,'seconds':time.monotonic()-start,**files})
    (out/'result.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt['commands'][-1]),flush=True)
    if r.returncode:print(r.stderr.decode('utf-8','replace')[-6000:]);r.check_returncode()
