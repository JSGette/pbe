"""Frozen native binary, independent syscall trace, no product changes."""
import argparse, datetime, hashlib, json, os, shutil, subprocess, time
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def write(path,value): path.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n')
p=argparse.ArgumentParser(); p.add_argument('--fixture',required=True); p.add_argument('--build',required=True)
p.add_argument('--scratch',required=True); p.add_argument('--output',required=True); a=p.parse_args()
assert os.name!='nt','strace discriminator uses Linux syscalls'
out=Path(a.output).resolve(); out.mkdir(parents=True,exist_ok=False)
scratch=Path(a.scratch).resolve(); scratch.mkdir(parents=True,exist_ok=False)
fixture_path=Path(a.fixture).resolve(); fixture=json.loads(fixture_path.read_text())
build_path=Path(a.build).resolve(); build=json.loads(build_path.read_text())
assert fixture['status']==build['status']=='pass'
exe=Path(build['normal']['worker']['path']); assert sha(exe)==build['normal']['worker']['sha256']
db=scratch/'graph.db'; source=Path(fixture['scratch'])/'graph.db'
assert not source.with_name('graph.db-wal').exists() or source.with_name('graph.db-wal').stat().st_size==0
data={'status':'running','fixture_receipt_sha256':sha(fixture_path),'build_receipt_sha256':sha(build_path),
      'binary_sha256':sha(exe),'sources':{},'scratch':str(scratch),'commands':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md']:
    digest=sha(path); dest=out/'sources'/digest/path.name; dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(path.read_bytes()); data['sources'][path.relative_to(ROOT).as_posix()]=digest
shutil.copy2(fixture_path,out/'fixture.json'); shutil.copy2(build_path,out/'build.json')
def event(action,**fields):
    with (out/'actions.jsonl').open('a',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps({'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'action':action,**fields})+'\n'); f.flush(); os.fsync(f.fileno())
def save(): write(out/'result.json',data)
event('copy_fixture_start',source=str(source),destination=str(db)); before=source.stat()
shutil.copyfile(source,db); source_hash=sha(source); assert sha(db)==source_hash
assert (before.st_size,before.st_mtime_ns)==(source.stat().st_size,source.stat().st_mtime_ns)
data['input_database_sha256']=source_hash; event('copy_fixture_verified',sha256=source_hash,bytes=before.st_size)
depth=max(map(int,fixture['roots'])); root=fixture['roots'][str(depth)]
command=[str(exe),'warm','--db',str(db),'--context',fixture['context'],'--label',root['value']['label'],'--count','100']
version=subprocess.run(['strace','--version'],capture_output=True,check=True)
(out/'strace-version.txt').write_bytes(version.stdout); data['strace_version_sha256']=sha(out/'strace-version.txt')
trace_path=out/'syscalls.txt'
for name,argv in [('before',command),('trace',['strace','-f','-ttt','-T','-yy','-e','trace=fsync,fdatasync,openat,close,flock,fcntl,pwrite64,unlink,unlinkat','-o',str(trace_path),*command]),('after',command)]:
    event('command_start',name=name,argv=argv); start=time.perf_counter_ns()
    r=subprocess.run(argv,capture_output=True,timeout=120)
    elapsed=time.perf_counter_ns()-start
    for stream,content in [('stdout',r.stdout),('stderr',r.stderr)]: (out/(name+'.'+stream+'.txt')).write_bytes(content)
    row={'name':name,'argv':argv,'exit_code':r.returncode,'process_wall_ns':elapsed,
         **{s+'_sha256':sha(out/(name+'.'+s+'.txt')) for s in ('stdout','stderr')}}
    data['commands'].append(row); save(); event('command_finish',**row); r.check_returncode()
    value=json.loads(r.stdout); assert value['record_reads']==100 and value['source_host_access_attempts']==0
    assert value['result']['root']==root['id'] and len(value['samples'])==100
    assert all(s['lookup']['sql_access']=={'denied':0,'reads':{'bindings':4,'records':5},'writes':{'leases':1}} for s in value['samples'])
data.update(status='pass',depth=depth,root=root['id'],syscalls_sha256=sha(trace_path)); save()
event('study_complete',status='pass'); print(json.dumps({'status':'pass','depth':depth,'output':str(out)}))
