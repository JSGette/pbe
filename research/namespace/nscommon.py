import sys,json,shutil,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('capture_common',HERE.parent/'capture/common.py')
capture=importlib.util.module_from_spec(spec);spec.loader.exec_module(capture)
save,sha,ident,binding=capture.save,capture.sha,capture.ident,capture.binding
class Campaign(capture.Campaign):
    def __init__(self,*args):
        super().__init__(*args);self.monitor=False
        dest=self.out/'namespace-harness';dest.mkdir()
        for p in HERE.iterdir():
            if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,dest/p.name)
        p=self.out/'provenance.json';v=json.loads(p.read_text());v['namespace_sources']={f.name:sha(f) for f in dest.iterdir()};save(p,v)
    def ns(self,path,action='inspect',**kw):
        v=self.call(path,action,op='namespace',**kw)
        return v.get('result',v) if kw.get('expect',0)==0 else v
