"""Immutable source snapshots and optimized dual-backend candidate builds."""
import argparse,hashlib,json,os,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--source',help='exact archived source directory for historical candidate replay');a=p.parse_args()
base=Path(a.root).resolve();out=base/f'build-{a.version}';out.mkdir(parents=True,exist_ok=False)
project=out/'source';shutil.copytree(Path(a.source) if a.source else ROOT/'research/g2suite/native',project)
if not a.source:
    reference=project/'src/reference';reference.mkdir(exist_ok=True)
    shutil.copy2(ROOT/'research/native/src/slice/store.rs',reference/'store.rs')
env=dict(os.environ)
# copy2 preserves mtimes; a shared Cargo target can otherwise reuse another
# manifest's newer binary for the same package name. Force source revalidation.
for source_file in project.rglob('*'):
    if source_file.is_file():os.utime(source_file,None)
if os.name=='nt':assert base.drive.upper()=='E:';env['CARGO_HOME']=str(base/'cargo')
env.update(CARGO_TARGET_DIR=str(base/'target'),LIBCLANG_PATH=str(base/'tooling/clang/native'),RUSTFLAGS='-C target-cpu=native',
           CFLAGS='/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native',
           CXXFLAGS='/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native',CARGO_BUILD_JOBS='4')
if os.name!='nt':env['BINDGEN_EXTRA_CLANG_ARGS']='-isystem /usr/lib/gcc/x86_64-linux-gnu/13/include'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
data={'status':'running','sources':{p.relative_to(project).as_posix():sha(p) for p in project.rglob('*') if p.is_file()},
      'environment':{k:env.get(k) for k in ['CARGO_HOME','CARGO_TARGET_DIR','LIBCLANG_PATH','RUSTFLAGS','CFLAGS','CXXFLAGS','CARGO_BUILD_JOBS','BINDGEN_EXTRA_CLANG_ARGS']},'commands':[]}
for name,argv in [('version',['rustc','--version','--verbose']),('build',['cargo','build','--offline','--locked','--profile','perf','--manifest-path',str(project/'Cargo.toml')])]:
    t=time.monotonic();r=subprocess.run(argv,env=env,capture_output=True)
    row={'argv':argv,'exit_code':r.returncode,'seconds':time.monotonic()-t}
    for stream in ['stdout','stderr']:
        dest=out/(name+'.'+stream+'.txt');dest.write_bytes(getattr(r,stream));row[stream+'_sha256']=sha(dest)
    data['commands'].append(row);(out/'build.json').write_text(json.dumps(data,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
    if r.returncode:print(r.stderr.decode('utf-8','replace')[-7000:]);r.check_returncode()
binary=base/'target/perf'/('pbe-g2-suite.exe' if os.name=='nt' else 'pbe-g2-suite');dest=out/binary.name;shutil.copy2(binary,dest)
data['binary']={'path':str(dest),'sha256':sha(dest)};data['status']='pass';(out/'build.json').write_text(json.dumps(data,indent=2),encoding='utf-8');print(json.dumps(data['binary']))
