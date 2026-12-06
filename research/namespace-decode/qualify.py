from pathlib import Path
import decodecommon,refscommon,refmodel
base=Path(__file__).parent.parent/'namespace-refs/qualify.py'
source=base.read_text().replace('from refscommon import Campaign,save,ident','from decodecommon import Campaign,save,ident').replace('from refmodel import model','from decodecommon import model').replace("a.version=='n9a'","a.version in ['n9a','n9p','n10a','n10p']")
# The inherited layout wrapper imports these modules again; point its model
# and Campaign at the same-format n9a oracle and current immutable binary.
refscommon.Campaign=decodecommon.Campaign;refmodel.model=decodecommon.model
scope={'__name__':'__main__','__file__':str(base)};exec(compile(source,str(base),'exec'),scope)
(scope['c'].out/'adapted-refs-qualification.py').write_text(source,encoding='utf-8',newline='\n')
