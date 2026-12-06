import json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'namespace'))
sys.path.insert(0,str(HERE.parent/'namespace-layout'))
import nscommon
from nscommon import save,sha,ident
class Campaign(nscommon.Campaign):
    def __init__(self,*args):
        super().__init__(*args);dest=self.out/'refs-harness';dest.mkdir()
        for p in HERE.iterdir():
            if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,dest/p.name)
        p=self.out/'provenance.json';v=json.loads(p.read_text());v['refs_sources']={f.name:sha(f) for f in dest.iterdir()};save(p,v)
