"""Post-timing retained-input and instrumentation checks; no new benchmark."""
import argparse,hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
p=argparse.ArgumentParser();p.add_argument('--host',choices=['windows','wsl'],required=True);p.add_argument('--output',required=True);a=p.parse_args()
out=Path(a.output);assert not out.exists()
matrix=load(HERE/f'results/{a.host}-matrix-v1/result.json');rows=[]
for shape in ('small','large'):
    fixture=load(HERE/f'results/{a.host}-matrix-v1/{shape}-fixture.json')
    db=Path(fixture['scratch'])/'graph.db';wal=db.with_name(db.name+'-wal')
    assert not wal.exists() or wal.stat().st_size==0
    before=db.stat();digest=sha(db);after=db.stat()
    assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
    if shape=='large':expected=load(ROOT/f'research/g2/results/{a.host}-fixture.json')['sha256']
    elif a.host=='windows':expected=matrix['fixtures'][shape]['input_db_sha256']
    else:expected=load(HERE/'results/wsl-small-trace-v2/result.json')['input_database_sha256']
    assert digest==expected,(shape,digest,expected)
    rows.append({'shape':shape,'path':str(db),'bytes':after.st_size,'sha256':digest,'unchanged':True})
build=load(HERE/f'results/{a.host}-build-v1/build.json')
assert sha(Path(build['binary']['path']))==build['binary']['sha256']
original=ROOT/'research/native/src/slice/store.rs';generated=HERE/'generated/store.rs'
receipt=load(HERE/'generated/instrumentation.json')
assert sha(original)==receipt['source_sha256'];assert sha(generated)==receipt['generated_sha256']
text=generated.read_text(encoding='utf-8')
prefix='// Generated diagnostic copy; see instrument.py and instrumentation.json.\n'
assert text.startswith(prefix);text=text[len(prefix):]
for change in reversed(receipt['changes']):
    assert text.count(change['new'])==1
    text=text.replace(change['new'],change['old'])
assert text.encode('utf-8')==original.read_bytes()
result={'status':'pass','host':a.host,'inputs':rows,'binary':build['binary'],
        'original_store_sha256':sha(original),'generated_store_sha256':sha(generated),
        'instrumentation_reversible':True,'verifier_sha256':sha(Path(__file__)),
        'scope':'post-timing input preservation; no performance measurement'}
out.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
