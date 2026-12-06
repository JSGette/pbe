"""Eight real concurrent writers, long multibyte rows; isolated E: journal."""
import argparse,gzip,hashlib,importlib.util,json,subprocess,sys,time
from pathlib import Path
HERE=Path(__file__).parent;REPO=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--child',type=int);p.add_argument('--host',default='windows');a=p.parse_args();out=Path(a.root)
source=REPO/'research/harness/run_logged.py'
if a.child is not None:
    spec=importlib.util.spec_from_file_location('journal',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.ACTIVITY=out/'journal'
    while not (out/'go').exists():time.sleep(.005)
    for n in range(200):module.append(dict(kind='concurrent-writer-test',id=f'{a.child}-{n}',writer=a.child,sequence=n,payload='Жx'*5000))
else:
    out.mkdir(parents=True,exist_ok=False);commands=[[sys.executable,'-X','utf8',str(Path(__file__)), '--root',str(out),'--child',str(i)] for i in range(8)]
    children=[subprocess.Popen(c,stdout=subprocess.PIPE,stderr=subprocess.PIPE) for c in commands];(out/'go').write_text('start')
    results=[]
    for c,proc in zip(commands,children):
        stdout,stderr=proc.communicate(timeout=60);results.append(dict(argv=c,exit_code=proc.returncode,stdout=stdout.decode(),stderr=stderr.decode()));assert proc.returncode==0,results[-1]
    raw=(out/'journal/actions.jsonl').read_bytes();rows=[json.loads(line) for line in raw.splitlines()]
    assert len(rows)==1600 and len({r['id'] for r in rows})==1600
    assert {(r['writer'],r['sequence']) for r in rows}=={(i,j) for i in range(8) for j in range(200)}
    assert all(r['payload']=='Жx'*5000 for r in rows)
    suffix='' if a.host=='windows' else '-'+a.host
    compressed=gzip.compress(raw,mtime=0);dest=HERE/('evidence/journal-stress'+suffix+'.jsonl.gz');assert not dest.exists();dest.write_bytes(compressed)
    record=dict(status='pass',writers=8,rows=1600,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),raw_sha256=hashlib.sha256(raw).hexdigest(),raw_bytes=len(raw),compressed_sha256=hashlib.sha256(compressed).hexdigest(),commands=results)
    (HERE/('journal-proof'+suffix+'.json')).write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n');print(json.dumps({k:v for k,v in record.items() if k!='commands'}))
