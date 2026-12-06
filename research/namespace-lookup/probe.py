import argparse,json,subprocess,time
from pathlib import Path
from lookupcommon import save,sha
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=base/f'namespace-lookup-{a.host}-probe-v2';out.mkdir()
build=json.loads((base/'build-n12q2/build.json').read_text());binary=Path(build['binary']['path']);assert sha(binary)==build['binary']['sha256']
argv=[str(binary),json.dumps(dict(op='namespace',action='codec-probe'))];save(out/'started.json',dict(argv=argv,binary_sha256=sha(binary)))
t=time.perf_counter();r=subprocess.run(argv,capture_output=True,encoding='utf-8');save(out/'command.json',dict(argv=argv,exit_code=r.returncode,seconds=time.perf_counter()-t,stdout=r.stdout,stderr=r.stderr));r.check_returncode()
result=json.loads(r.stdout)['result'];assert result['status']=='pass' and result['checks']>5000
save(out/'complete.json',dict(status='pass',result=result,binary_sha256=sha(binary),build_sha256=sha(base/'build-n12q2/build.json')));print(json.dumps(result))
