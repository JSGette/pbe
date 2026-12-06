import json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'namespace'))
import nscommon
from nscommon import save,sha,ident
class Campaign(nscommon.Campaign):
    def __init__(self,*args):
        super().__init__(*args);dest=self.out/'checkpoint-harness';dest.mkdir()
        for p in HERE.iterdir():
            if p.suffix in ('.py','.rs','.md','.json'):shutil.copy2(p,dest/p.name)
        p=self.out/'provenance.json';v=json.loads(p.read_text());v['checkpoint_sources']={f.name:sha(f) for f in dest.iterdir()};save(p,v)
def files(path):return {p.name:p.stat().st_size for p in path.iterdir() if p.is_file()}
def bounds(q):
    m=q//4;return m,m//2,32+(m//4//4096)*4120+(1<<20)
def check_envelope(path,q):
    fs=files(path);packs=sum(v for k,v in fs.items() if k.startswith('pack-'));meta=sum(fs.values())-packs;m,w,t=bounds(q)
    assert meta<=m and packs+m<=q and fs.get('index.db-wal',0)<=w
    return dict(files=fs,metadata_bytes=meta,pack_bytes=packs,quota=q,wal_cap=w,transaction_reserve=t)
