from pathlib import Path
import lookupcommon,refscommon,refmodel
base=Path(__file__).parent.parent/'namespace-refs/qualify.py'
source=base.read_text().replace('from refscommon import Campaign,save,ident','from lookupcommon import Campaign,save,ident').replace('from refmodel import model','from lookupcommon import model').replace("a.version=='n9a'","a.version=='n12a'")
refscommon.Campaign=lookupcommon.Campaign;refmodel.model=lookupcommon.model
scope={'__name__':'__main__','__file__':str(base)};exec(compile(source,str(base),'exec'),scope)
(scope['c'].out/'adapted-refs-qualification.py').write_text(source,encoding='utf-8',newline='\n')
