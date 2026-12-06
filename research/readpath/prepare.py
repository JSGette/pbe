"""Create a new source snapshot; leave measured v9 and original Store unchanged."""
import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--name',default='v1');a=p.parse_args();base=Path(a.root)
dest=base/('readpath-source-'+a.name);shutil.copytree(base/'build-v9/source',dest)
main=dest/'src/main.rs';text=main.read_text(encoding='utf-8')
text='mod read_epoch;\n'+text
old='Some("p04")=>p04::run(&config),';assert text.count(old)==1
text=text.replace(old,old+'Some("readpath")=>read_epoch::run(&config),')
main.write_text(text,encoding='utf-8',newline='\n');shutil.copy2(HERE/'read_epoch.rs',dest/'src/read_epoch.rs')
receipt={'sources':{p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()},
         'parent':'build-v9/source','change':'new readpath module and dispatch only; original Store unchanged'}
(base/('readpath-source-'+a.name+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'source':str(dest),'files':len(receipt['sources'])}))
