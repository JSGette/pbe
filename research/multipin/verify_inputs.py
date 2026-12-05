"""Post-timing retained-input and compiled-source preservation checks."""
import argparse,hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--output',required=True);a=p.parse_args();out=Path(a.output);assert not out.exists()
matrix=load(HERE/f'results/{a.host}-matrix-v1/result.json');rows=[]
for shape in ('small','large'):
    f=load(HERE/f'results/{a.host}-matrix-v1/{shape}-fixture.json');db=Path(f['scratch'])/'graph.db';wal=db.with_name(db.name+'-wal')
    assert not wal.exists() or wal.stat().st_size==0
    before=db.stat();digest=sha(db);after=db.stat();assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
    assert digest==matrix['fixtures'][shape]['input_db_sha256']
    rows.append({'shape':shape,'path':str(db),'bytes':after.st_size,'sha256':digest,'unchanged':True})
build=load(HERE/f'results/{a.host}-build-v1/build.json');assert sha(build['binary']['path'])==build['binary']['sha256']
paths=['research/native/src/slice/store.rs','research/native/src/slice/sqlite_memory.rs','research/native/src/bin/pbe-multipin.rs','research/multipin/group.rs','research/native/Cargo.toml','research/native/Cargo.lock','research/multipin/PROTOCOL.md']
for path in paths:assert sha(ROOT/path)==build['sources'][path]
assert sha(ROOT/'research/native/src/slice/store.rs')=='a434f8ed2787cfbb6ab4611c60a67c90ffef2f9b052a5538376697f24f079ecc'
result={'status':'pass','host':a.host,'inputs':rows,'binary':build['binary'],'sources_current_equal_compiled':paths,'verifier_sha256':sha(Path(__file__))}
out.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
