"""Immutable O3 supervisor build; reuse the previously qualified normal worker."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'))
from check import source_snapshot
from measure import sha

def snapshot(out):
    result=source_snapshot(out)
    for path in [ROOT/'research/native/src/bin/pbe-workers.rs',*HERE.glob('*.py'),HERE/'PROTOCOL.md',HERE/'OUTPUT-AMENDMENT.md']:
        digest=sha(path);dest=out/'sources'/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());result[path.relative_to(ROOT).as_posix()]=digest
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--bin-dir',required=True);p.add_argument('--prior-build',required=True);a=p.parse_args()
    out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False);bins=Path(a.bin_dir).resolve();bins.mkdir(parents=True,exist_ok=False)
    prior=Path(a.prior_build).resolve();old=json.loads(prior.read_text(encoding='utf-8'));worker=Path(old['binaries']['normal']['path'])
    assert old['status']=='pass' and sha(worker)==old['binaries']['normal']['sha256']
    env={**os.environ,'RUSTFLAGS':'-C target-cpu=native','CFLAGS':'/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native'}
    data={'sources':snapshot(out),'prior_build':str(prior),'prior_build_sha256':sha(prior),'worker':{'path':str(worker),'sha256':sha(worker)},'environment':{k:env[k] for k in ('RUSTFLAGS','CFLAGS')},'commands':[]}
    def save(): (out/'build.json').write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
    for name,argv in [('version',['rustc','--version','--verbose']),('unit',['cargo','test','--locked','--profile','perf','--manifest-path','research/native/Cargo.toml','--bin','pbe-workers']),('build',['cargo','rustc','--locked','--profile','perf','--manifest-path','research/native/Cargo.toml','--bin','pbe-workers','--','-A','dead_code'])]:
        r=subprocess.run(argv,cwd=ROOT,env=env,capture_output=True)
        for stream,value in [('stdout',r.stdout),('stderr',r.stderr)]: (out/f'{name}.{stream}.txt').write_bytes(value)
        data['commands'].append({'name':name,'argv':argv,'exit_code':r.returncode,**{s+'_sha256':sha(out/f'{name}.{s}.txt') for s in ('stdout','stderr')}});save();r.check_returncode()
        if name=='unit': assert b'test result: ok. 6 passed' in r.stdout
        print(json.dumps({'step':name,'status':'pass'}),flush=True)
    source=Path(env.get('CARGO_TARGET_DIR',ROOT/'research/native/target'))/'perf'/('pbe-workers.exe' if os.name=='nt' else 'pbe-workers')
    dest=bins/source.name;shutil.copy2(source,dest);data['supervisor']={'path':str(dest),'sha256':sha(dest)};data['status']='pass';save()
if __name__=='__main__':main()
