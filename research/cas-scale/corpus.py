import argparse
from common_scale import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();c=Scale(a.root,'sc2','cas-scale-corpus-sc2','windows');path=c.out/'corpus';v=c.corpus(path,100000000);verified=verify_corpus(path);save(c.out/'summary.json',dict(status='pass',corpus=str(path),native=v,verified=verified));print(json.dumps(verified))
