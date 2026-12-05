"""Final candidate regression set; retain independent output directories."""
import json,os,subprocess,sys
from pathlib import Path
base,host=sys.argv[1:];here=Path(__file__).parent
commands=[['correctness.py','--version','v9','--name','correctness-v9-bloom'],['p03_lifetime.py','--version','v9'],['p05_correctness.py','--version','v9','--name','p05-correctness-v9'],['p05_epoch.py','--host',host,'--proof-only','--version','v9']]
for script,*args in commands:
    command=[sys.executable,'-X','utf8',str(here/script),'--root',base,*args];print(json.dumps({'argv':command,'environment':{'PBE_ROCKS_BLOOM':'1'}}),flush=True)
    subprocess.run(command,env=dict(os.environ,PBE_ROCKS_BLOOM='1'),check=True)
