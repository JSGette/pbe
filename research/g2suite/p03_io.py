"""Linux per-file syscall write accounting, explicitly observer-perturbed."""
import argparse,gzip,hashlib,json,os,re,shutil,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();assert os.name!='nt'
base=Path(a.root);out=base/'p03-io-v6';out.mkdir(exist_ok=False)
for path in [Path(__file__),Path(__file__).with_name('P03-IO-PROTOCOL.md')]:shutil.copy2(path,out/path.name)
build=json.loads((base/'build-v6/build.json').read_text());binary=build['binary']['path'];rows=[]
version=subprocess.check_output(['strace','--version'],text=True);(out/'strace-version.txt').write_text(version)
for backend in ['sqlite','rocks']:
    fixture=out/backend
    operations=[dict(op='ingest',count=100000,batch=1024,sizes='mixed',version=0),dict(op='ingest',count=100000,batch=1024,sizes='mixed',version=1),dict(op='delete',start=50000,count=50000)]+[dict(op=op) for op in ['relocate','gc','compact']]
    for i,op in enumerate(operations):
        cfg=dict(backend=backend,path=str(fixture),**op);prefix=out/f'{backend}-{i}.trace'
        argv=['strace','-ff','-yy','-s','16','-e','trace=write,pwrite64,writev,pwritev,fsync,fdatasync','-o',str(prefix),binary,json.dumps(cfg,separators=(',',':'))]
        start=time.monotonic();proc=subprocess.run(argv,env=dict(os.environ,PBE_ROCKS_BLOOM='1'),capture_output=True,text=True);assert proc.returncode==0,(cfg,proc.stderr,proc.stdout)
        value=json.loads(proc.stdout);totals={};traces=[]
        for path in sorted(out.glob(prefix.name+'.*')):
            data=path.read_bytes();text=data.decode();trace_count=0
            for line in text.splitlines():
                if not re.match(r'^(?:write|pwrite64|writev|pwritev)\(',line):continue
                m=re.match(r'^(\w+)\(\d+<(.+?)>,.* = (-?\d+)(?: |$)',line);assert m,line
                target=m[2];written=int(m[3]);assert written>=0,line
                if not target.startswith(str(fixture)+'/'):continue
                name=Path(target).name
                if name.startswith('pack-'):kind='pack'
                elif name.endswith('.db-wal'):kind='sqlite_wal'
                elif name.endswith('.db'):kind='sqlite_db'
                elif name.endswith('.sst'):kind='rocks_sst'
                elif re.fullmatch(r'\d+\.log',name):kind='rocks_wal'
                elif name.startswith('MANIFEST-'):kind='rocks_manifest'
                else:kind='other_metadata'
                totals[kind]=totals.get(kind,0)+written;trace_count+=1
            compressed=path.with_suffix(path.suffix+'.gz')
            with compressed.open('wb')as f:
                with gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0)as z:z.write(data)
            # Raw traces remain on E-backed WSL; archive only compressed copies.
            traces.append({'file':compressed.name,'uncompressed_sha256':hashlib.sha256(data).hexdigest(),'writes':trace_count})
        row={'config':cfg,'argv':argv,'exit_code':proc.returncode,'stdout':proc.stdout,'stderr':proc.stderr,'value':value,'observer_wall_seconds':time.monotonic()-start,'write_bytes':totals,'traces':traces};rows.append(row)
        with (out/'progress.jsonl').open('a')as f:f.write(json.dumps({'backend':backend,'op':op['op'],'write_bytes':totals})+'\n')
(out/'result.json').write_text(json.dumps({'status':'pass','binary':build['binary'],'rows':rows,'scope':'successful syscall-return bytes, not block device or NAND writes'},indent=2));print(json.dumps({'status':'pass','rows':len(rows)}))
