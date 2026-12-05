"""Large chunk boundary and Linux real libc ENOSPC error propagation."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
from runner import Runner
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);p.add_argument('--version',default='v9');p.add_argument('--name');a=p.parse_args();base=Path(a.root);out=base/(a.name or ('p03-boundaries-'+a.version));out.mkdir(exist_ok=False)
for path in [Path(__file__),Path(__file__).with_name('enospc.c')]:shutil.copy2(path,out/path.name)
build=json.loads((base/('build-'+a.version)/'build.json').read_text());r=Runner(build['binary']['path'],out/'native');cases=[]
def call(kind,path,op,**kw):return r.call(dict(backend=kind,path=str(path),op=op,**kw),env={'PBE_ROCKS_BLOOM':'1'})
for kind in ['sqlite','rocks']:
    for cap in [32,96,256]:
        path=out/f'{kind}-{cap}';call(kind,path,'ingest',count=64,batch=2,sizes='1048576',budget_mib=cap)
        row=call(kind,path,'read',count=64,inventory=64,distribution='sequential',sizes='1048576',budget_mib=cap);assert row['value']['result']['verified']==64
        relocation=call(kind,path,'relocate',budget_mib=cap);assert relocation['os_peak_rss_bytes_at_completion']<=cap<<20
        details=relocation['value']['result']['details'];assert details['peak_batch_bytes']<=details['batch_window_bytes']
        call(kind,path,'gc',budget_mib=cap);call(kind,path,'read',count=64,inventory=64,distribution='sequential',sizes='1048576',budget_mib=cap)
        cases.append({'backend':kind,'case':'1MiB-boundary-relocation','budget_mib':cap,'rss_bytes':relocation['os_peak_rss_bytes_at_completion'],'row_id':relocation['id'],'pass':True})
if os.name!='nt':
    library=out/'enospc.so';argv=['cc','-O3','-march=native','-mtune=native','-fPIC','-shared',str(out/'enospc.c'),'-o',str(library),'-ldl'];proc=subprocess.run(argv,capture_output=True,text=True);proc.check_returncode()
    (out/'shim-build.json').write_text(json.dumps({'argv':argv,'exit_code':proc.returncode,'stdout':proc.stdout,'stderr':proc.stderr,'binary_sha256':hashlib.sha256(library.read_bytes()).hexdigest()},indent=2))
    for kind,suffix in [('sqlite','.db-wal'),('rocks','.log')]:
        path=out/(kind+'-enospc');call(kind,path,'atomic',start=1)
        row=r.call(dict(backend=kind,path=str(path),op='atomic',start=17),env={'PBE_ROCKS_BLOOM':'1','LD_PRELOAD':str(library),'PBE_ENOSPC_SUFFIX':suffix},expect=2)
        assert any(token in row['value']['error'].lower() for token in ['space','full','i/o']),row
        old=call(kind,path,'check-atomic',start=1)['value']['result'];new=call(kind,path,'check-atomic',start=17)['value']['result']
        assert old['details']['present'] and not new['details']['present'],(old,new)
        cases.append({'backend':kind,'case':'ENOSPC-after-pack-sync-before-index-publication','pass':True,'scope':'libc write failure injection; not full volume or power cut'})
(out/'result.json').write_text(json.dumps({'status':'pass','host':a.host,'binary':build['binary'],'cases':cases},indent=2));print(json.dumps({'status':'pass','cases':len(cases)}))
