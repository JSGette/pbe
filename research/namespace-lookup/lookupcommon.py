import json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'namespace-prefix'))
import prefixcommon,refscommon,refmodel
from prefixcommon import save,sha,ident
class Campaign(prefixcommon.Campaign):
 def __init__(self,*args):
  super().__init__(*args);dest=self.out/'lookup-harness';dest.mkdir()
  for p in HERE.iterdir():
   if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,dest/p.name)
  p=self.out/'provenance.json';v=json.loads(p.read_text());v['lookup_sources']={f.name:sha(f) for f in dest.iterdir()};save(p,v)
def model(version):
 return refmodel.model(version) if version=='n6a' else refmodel
