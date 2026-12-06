import argparse, subprocess, sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);a=p.parse_args()
here=Path(__file__).parent
for script,group,extra in [(here/'proof.py','proof',[]),(here/'bounds.py','bounds',[]),(here/'negative.py','fixed',['--fixed']),(here.parent/'execution/proof.py','actions',[]),(here.parent/'composition/proof.py','numeric',[])]:
    argv=[sys.executable,str(script),'--root',a.root,'--version',a.version,'--name',f'capture-{a.host}-{group}-{a.version}','--host',a.host,*extra]
    print('qualify',group,flush=True);subprocess.run(argv,check=True)
