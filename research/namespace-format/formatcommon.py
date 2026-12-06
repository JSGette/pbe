import json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'namespace-prefix'))
import prefixcommon,refmodel
from prefixcommon import save,sha,ident
class Campaign(prefixcommon.Campaign):
 def __init__(self,*args):
  super().__init__(*args);dest=self.out/'format-harness';dest.mkdir()
  for p in HERE.iterdir():
   if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,dest/p.name)
  p=self.out/'provenance.json';v=json.loads(p.read_text());v['format_sources']={f.name:sha(f) for f in dest.iterdir()};save(p,v)
def model(version):
 assert version in ['n6a','n11a']
 return refmodel if version=='n11a' else refmodel.model(version)
