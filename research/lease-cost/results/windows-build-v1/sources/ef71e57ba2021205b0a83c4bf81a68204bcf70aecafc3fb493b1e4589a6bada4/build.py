"""One host-tuned binary with runtime timing on/off and immutable receipts."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--bin-dir',required=True);p.add_argument('--target',required=True);a=p.parse_args()
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
bins=Path(a.bin_dir).resolve();bins.mkdir(parents=True,exist_ok=False)
target=Path(a.target).resolve();assert os.name!='nt' or target.drive.upper()=='E:'
env={**os.environ,'CARGO_TARGET_DIR':str(target),'RUSTFLAGS':'-C target-cpu=native',
     'CFLAGS':'/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native'}
data={'status':'running','sources':{},'environment':{k:env[k] for k in ('CARGO_TARGET_DIR','RUSTFLAGS','CFLAGS')},'commands':[]}
files=[ROOT/'research/native/Cargo.toml',ROOT/'research/native/Cargo.lock',ROOT/'research/native/src/bin/pbe-lease-cost.rs',
       ROOT/'research/native/src/slice/store.rs',ROOT/'research/native/src/slice/sqlite_memory.rs',*HERE.glob('*.py'),HERE/'PROTOCOL.md',* (HERE/'generated').glob('*')]
for path in files:
    digest=sha(path);dest=out/'sources'/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());data['sources'][path.relative_to(ROOT).as_posix()]=digest
def save(): (out/'build.json').write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
save()
for name,argv in [('version',['rustc','--version','--verbose']),('build',['cargo','rustc','--offline','--locked','--profile','perf','--manifest-path','research/native/Cargo.toml','--bin','pbe-lease-cost','--','-A','dead_code'])]:
    r=subprocess.run(argv,cwd=ROOT,env=env,capture_output=True)
    for stream,value in [('stdout',r.stdout),('stderr',r.stderr)]: (out/(name+'.'+stream+'.txt')).write_bytes(value)
    data['commands'].append({'name':name,'argv':argv,'exit_code':r.returncode,**{s+'_sha256':sha(out/(name+'.'+s+'.txt')) for s in ('stdout','stderr')}});save();r.check_returncode()
    if name=='version': assert b'rustc 1.94.0' in r.stdout
extension='.exe' if os.name=='nt' else '';source=target/'perf'/('pbe-lease-cost'+extension);dest=bins/source.name
shutil.copy2(source,dest);data['binary']={'path':str(dest),'sha256':sha(dest)};data['status']='pass';save();print(json.dumps(data['binary']))
