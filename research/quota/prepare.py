"""Extend an immutable v9 source snapshot without changing the prior controls."""
import argparse,hashlib,json,shutil
from pathlib import Path
here=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);dest=base/('quota-source-'+a.version)
shutil.copytree(base/'build-v9/source',dest)
main=dest/'src/main.rs';text=main.read_text(encoding='utf-8');old='Some("p04")=>p04::run(&config),';assert text.count(old)==1
main.write_text('mod quota;\n'+text.replace(old,old+'Some("quota")=>quota::run(&config),'),encoding='utf-8',newline='\n')
storage=dest/'src/storage.rs';storage.write_text(storage.read_text(encoding='utf-8')+'\ninclude!("quota_storage.rs");\n',encoding='utf-8',newline='\n')
for name in ['quota.rs','quota_storage.rs']:shutil.copy2(here/name,dest/'src'/name)
receipt={'parent':'build-v9/source','sources':{p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()}}
(base/('quota-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'source':str(dest),'files':len(receipt['sources'])}))
