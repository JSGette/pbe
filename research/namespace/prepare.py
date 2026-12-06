import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);dest=base/('namespace-source-'+a.version);shutil.copytree(base/'build-s3/source',dest)
for name in ['namespace.rs','namespace_api.rs']:shutil.copy2(HERE/name,dest/'src'/name)
def edit(name,old,new):
    p=dest/name;s=p.read_text(encoding='utf-8');assert s.count(old)==1,(name,old);p.write_text(s.replace(old,new),encoding='utf-8',newline='\n')
edit('src/main.rs','Some("execution")=>composition::execution_run(&config),','Some("execution")=>composition::execution_run(&config),Some("namespace")=>composition::namespace_run(&config),')
p=dest/'src/composition.rs';p.write_text(p.read_text(encoding='utf-8')+'\ninclude!("namespace_api.rs");\n',encoding='utf-8',newline='\n')
edit('src/forest.rs','let root=load(s,snapshot,"snapshot")?;ensure!', 'let root=load(s,snapshot,"snapshot")?;if root.data==b"namespace/radix-v1"{return super::namespace::resolve_blob(s,snapshot,path);}ensure!')
edit('src/arena.rs','total<=1<<30&&total%(1<<20)==0','(total<=1<<30||(total<=4u64<<30&&serde_json::from_slice::<Value>(&fs::read(self.dir.join("quota.json"))?)?["version"]=="namespace/1"))&&total%(1<<20)==0')
receipt=dict(parent='build-s3/source',sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
