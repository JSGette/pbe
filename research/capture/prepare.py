import argparse, hashlib, json, shutil
from pathlib import Path
HERE = Path(__file__).parent
p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
p.add_argument('--version', required=True)
a = p.parse_args()
base = Path(a.root)
dest = base / ('capture-source-' + a.version)
shutil.copytree(base / 'build-e3/source', dest)
shutil.copy2(HERE / 'forest.rs', dest / 'src/forest.rs')
shutil.copy2(HERE / 'edits.rs', dest / 'src/edits.rs')
shutil.copy2(HERE / 'indexed_put.rs', dest / 'src/indexed_put.rs')
path = dest / 'src/main.rs'
s = path.read_text(encoding='utf-8')
old = ' let config:Value=serde_json::from_str(&arg)?;match'
assert s.count(old) == 1
s = s.replace(old, ' let mut config:Value=serde_json::from_str(&arg)?;if let Some(path)=config["config_file"].as_str(){use std::io::Read;let mut data=Vec::new();std::fs::File::open(path)?.take(1048577).read_to_end(&mut data)?;anyhow::ensure!(data.len()<=1048576,"config byte bound");config=serde_json::from_slice(&data)?;}match')
s = s.replace('match config["op"]', 'composition::REFERENCE_PUT.store(config["reference_put"]==true,std::sync::atomic::Ordering::Relaxed);match config["op"]')
s = s.replace('result["allocation"]=accounting::snapshot();', 'result["allocation"]=accounting::snapshot();result["record_id_calls"]=json!(composition::ID_CALLS.load(std::sync::atomic::Ordering::Relaxed));')
path.write_text(s, encoding='utf-8', newline='\n')
path = dest / 'src/execution.rs'
s = path.read_text(encoding='utf-8')
old = 'forest::capture(&mut s,Path::new(c["workspace"].as_str().context("workspace")?),q,c["pause"].as_str()==Some("after_capture"))?'
assert s.count(old) == 1
s = s.replace(old, 'forest::capture(&mut s,Path::new(c["workspace"].as_str().context("workspace")?),q,c)?')
anchor = '  "query"=>forest::query'
assert s.count(anchor) == 1
s = s.replace(anchor, '  "source-head"=>forest::head(&mut s,q,c)?,\n  "source-edit"=>forest::edit(&mut s,q,c)?,\n' + anchor)
path.write_text(s, encoding='utf-8', newline='\n')
path = dest / 'src/composition.rs'
s = path.read_text(encoding='utf-8')
old = ' let mut rows=Vec::new();let mut extra=Vec::<Change>::new();'
assert s.count(old) == 1
signature = 'fn put(s:&mut Store,records:&[Record],bindings:&[(Vec<u8>,Vec<u8>)],q:u64)->Result<()>{'
assert s.count(signature) == 1
s = s.replace(signature, signature + '\n put_extra(s,records,bindings,&[],q)\n}\nfn put_extra(s:&mut Store,records:&[Record],bindings:&[(Vec<u8>,Vec<u8>)],changes:&[Change],q:u64)->Result<()>{')
s = s.replace(old, ' let mut rows=Vec::new();let mut extra=changes.to_vec();')
s = s.replace('fn put_extra(s:', 'fn put_extra_reference(s:', 1)
s = s.replace('fn id(&self)->Vec<u8>{', 'fn id(&self)->Vec<u8>{ID_CALLS.fetch_add(1,std::sync::atomic::Ordering::Relaxed);', 1)
s += '\ninclude!("indexed_put.rs");\n'
path.write_text(s, encoding='utf-8', newline='\n')
receipt = {'parent': 'build-e3/source', 'sources': {
    p.relative_to(dest).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
    for p in dest.rglob('*') if p.is_file()}}
(base / ('capture-source-' + a.version + '.json')).write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps({'source': str(dest), 'files': len(receipt['sources'])}))
