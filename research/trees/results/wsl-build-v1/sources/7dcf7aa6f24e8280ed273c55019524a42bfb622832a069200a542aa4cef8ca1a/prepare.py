"""Immutable normal and deterministic lifecycle-probe O3 builds."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'))
from check import source_snapshot
from measure import sha
def snapshot(out):
    values=source_snapshot(out)
    for path in [ROOT/'research/native/src/lifetime.rs',ROOT/'research/native/src/actions.rs',ROOT/'research/native/src/source_tree.rs',ROOT/'research/native/src/bin/pbe-tree.rs',ROOT/'research/native/src/bin/pbe-actions.rs',ROOT/'research/native/src/bin/pbe-action-tool.rs',*HERE.glob('*.py'),HERE/'PROTOCOL.md',ROOT/'research/workers/run.py',ROOT/'research/workers/audit_outputs.py']:
        digest=sha(path);target=out/'sources'/digest/path.name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes());values[path.relative_to(ROOT).as_posix()]=digest
    return values
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--bin-dir',required=True);a=p.parse_args()
    out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False);bins=Path(a.bin_dir).resolve();bins.mkdir(parents=True,exist_ok=False)
    env={**os.environ,'RUSTFLAGS':'-C target-cpu=native','CFLAGS':'/O2 /Ob3 /arch:AVX2' if os.name=='nt' else '-O3 -march=native -mtune=native'}
    data={'sources':snapshot(out),'environment':{k:env[k] for k in ('RUSTFLAGS','CFLAGS')},'commands':[],'normal':{},'probe':{}}
    def save(): (out/'build.json').write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
    steps=[('version',['rustc','--version','--verbose'],None)]
    for name,binary,count in [('supervisor','pbe-actions',6),('worker','pbe-action-tool',6),('tree','pbe-tree',6)]:
        steps.append((name+'-unit',['cargo','test','--locked','--profile','perf','--manifest-path','research/native/Cargo.toml','--bin',binary],count))
    for mode in ('normal','probe'):
        for name,binary in [('supervisor','pbe-actions'),('worker','pbe-action-tool'),('tree','pbe-tree')]:
            argv=['cargo','rustc','--locked','--profile','perf','--manifest-path','research/native/Cargo.toml','--bin',binary]
            if mode=='probe':argv+=['--features','lifecycle-probe']
            steps.append((mode+'-'+name,argv+['--','-A','dead_code'],None))
    for name,argv,count in steps:
        r=subprocess.run(argv,cwd=ROOT,env=env,capture_output=True)
        for stream,value in [('stdout',r.stdout),('stderr',r.stderr)]:(out/f'{name}.{stream}.txt').write_bytes(value)
        data['commands'].append({'name':name,'argv':argv,'exit_code':r.returncode,'expected_tests':count,**{s+'_sha256':sha(out/f'{name}.{s}.txt') for s in ('stdout','stderr')}});save();r.check_returncode()
        if count:assert f'test result: ok. {count} passed'.encode() in r.stdout
        if name.startswith(('normal-','probe-')):
            mode,kind=name.split('-');binary='pbe-actions' if kind=='supervisor' else 'pbe-tree' if kind=='tree' else 'pbe-action-tool';extension='.exe' if os.name=='nt' else ''
            source=Path(env.get('CARGO_TARGET_DIR',ROOT/'research/native/target'))/'perf'/(binary+extension);target=bins/(name+extension);shutil.copy2(source,target);data[mode][kind]={'path':str(target),'sha256':sha(target)};save()
        print(json.dumps({'step':name,'status':'pass'}),flush=True)
    data['status']='pass';save()
if __name__=='__main__':main()
