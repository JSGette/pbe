from pathlib import Path
import prefixcommon,refscommon,refmodel
base=Path(__file__).parent.parent/'namespace-refs/qualify.py'
source=base.read_text().replace('from refscommon import Campaign,save,ident','from prefixcommon import Campaign,save,ident').replace('from refmodel import model','from prefixcommon import model').replace("a.version=='n9a'","a.version in ['n10a','n10p','n11a','n11p']")
refscommon.Campaign=prefixcommon.Campaign;refmodel.model=prefixcommon.model
scope={'__name__':'__main__','__file__':str(base)};exec(compile(source,str(base),'exec'),scope)
(scope['c'].out/'adapted-refs-qualification.py').write_text(source,encoding='utf-8',newline='\n')
