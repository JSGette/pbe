import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--fast-identity',action='store_true');a=p.parse_args();base=Path(a.root);dest=base/('namespace-opt-source-'+a.version);shutil.copytree(base/'build-n3/source',dest)
def edit(name,old,new):
    p=dest/name;s=p.read_text();assert s.count(old)==1,(name,old);p.write_text(s.replace(old,new),encoding='utf-8',newline='\n')
shutil.copy2(HERE/'namespace_batch.rs',dest/'src/namespace_batch.rs')
p=dest/'src/namespace.rs';p.write_text(p.read_text()+'\ninclude!("namespace_batch.rs");\n',encoding='utf-8',newline='\n')
old='for e in edits{let path=e["path"].as_str().context("edit path")?;let entry=if e["delete"]==true{None}else{Some(namespace_entry(&mut tx,e)?)};root=tx.edit(&root,path,entry)?;}'
new='if c["sequential_edits"]==true{'+old+'}else{let mut changes=Vec::new();for e in edits{let path=e["path"].as_str().context("edit path")?.to_owned();let value=if e["delete"]==true{None}else{Some(namespace_entry(&mut tx,e)?)};changes.push((path,value));}root=tx.edit_batch(&root,changes)?;}'
edit('src/namespace_api.rs',old,new)
if a.fast_identity:
    shutil.copy2(HERE/'fast_identity.rs',dest/'src/fast_identity.rs')
    old='unhex(&crate::original_store::identity(&self.kind,&self.data,&self.refs.iter().map(|r|hex(r)).collect::<Vec<_>>())).unwrap()'
    edit('src/composition.rs',old,'fast_record_id(self)')
    edit('src/namespace_api.rs','"inspect"=>{let Backend::Sql','"identity-proof"=>record_identity_proof()?,"inspect"=>{let Backend::Sql')
    p=dest/'src/composition.rs';p.write_text(p.read_text()+'\ninclude!("fast_identity.rs");\n',encoding='utf-8',newline='\n')
receipt=dict(parent='build-n3/source',fast_identity=a.fast_identity,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-opt-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
