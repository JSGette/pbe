import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);dest=base/('execution-source-'+a.version);shutil.copytree(base/'build-c3/source',dest)
def edit(name,old,new):
    p=dest/name;t=p.read_text(encoding='utf-8');assert t.count(old)==1,(name,old);p.write_text(t.replace(old,new),encoding='utf-8',newline='\n')
edit('src/main.rs','mod composition;','mod composition;\nmod lifetime;')
edit('src/main.rs','Some("composition")=>composition::run(&config),','Some("composition")=>composition::run(&config),Some("execution")=>composition::execution_run(&config),')
edit('src/main.rs','fn main(){','fn main(){if std::env::args().nth(1).as_deref()==Some("--execution-leaf"){composition::leaf_main();return;}')
p=dest/'src/composition.rs';p.write_text(p.read_text(encoding='utf-8')+'\ninclude!("execution.rs");\n',encoding='utf-8',newline='\n')
shutil.copy2(ROOT/'research/native/src/lifetime.rs',dest/'src/lifetime.rs')
p=dest/'Cargo.toml';p.write_text(p.read_text(encoding='utf-8')+'\n[features]\nlifecycle-probe = []\n',encoding='utf-8',newline='\n')
t=(ROOT/'research/native/src/source_tree.rs').read_text(encoding='utf-8');part=t[t.index('pub fn name_valid'):t.index('fn put<T:Serialize>')]
(dest/'src/source_validation.rs').write_text(part,encoding='utf-8',newline='\n')
t=(ROOT/'research/native/src/actions.rs').read_text(encoding='utf-8');part=t[t.index('fn valid_id'):t.index('pub struct Store')]
part=part.replace('self.nodes.len()<=256','self.nodes.len()<=64').replace('self.roots.len()<=256','self.roots.len()<=16')
part=part.replace('node.sources.len()<=256 && node.deps.len()<=256','node.sources.len()+node.deps.len()<=32')
(dest/'src/action_plan.rs').write_text(part,encoding='utf-8',newline='\n')
for name in ['execution.rs','forest.rs','processes.rs']:shutil.copy2(HERE/name,dest/'src'/name)
receipt={'parent':'build-c3/source + original source validation/Plan/lifetime','sources':{p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()}}
(base/('execution-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps({'source':str(dest),'files':len(receipt['sources'])}))
