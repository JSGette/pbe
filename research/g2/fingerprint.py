"""Stream a completed fixture digest after all timing; never load it into RAM."""
import argparse, datetime, hashlib, json
from pathlib import Path

p=argparse.ArgumentParser(); p.add_argument('--result',required=True); p.add_argument('--output',required=True)
a=p.parse_args(); result_path=Path(a.result); result=json.loads(result_path.read_text(encoding='utf-8'))
assert result['status']=='pass' and not result['pilot']
db=Path(result['scratch'])/'graph.db'; wal=db.with_name(db.name+'-wal')
assert not wal.exists() or wal.stat().st_size==0
before=db.stat()
with db.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
after=db.stat(); assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
out=Path(a.output); assert not out.exists()
value={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'host':result['host'],
       'path':str(db),'bytes':after.st_size,'sha256':digest,
       'result_sha256':hashlib.sha256(result_path.read_bytes()).hexdigest(),
       'scope':'post-measurement retained database fingerprint, not another benchmark'}
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n'); print(json.dumps(value))
