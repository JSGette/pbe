"""Preserved e2 negative control: a missing definition was incorrectly reused."""
import argparse
from fixtures import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,'e2',f'execution-{a.host}-negative-e2',a.host);path,w,plan=fixture(c,'missing-definition');o=seal(c,path,w);c.call(path,'build',context=o['context']);_,_,keys=expected(o)
db=sqlite3.connect(path/'index.db');db.execute('DELETE FROM cas_bindings WHERE k=?',(binding(o['context'],'//:build'),));db.execute('DELETE FROM cas_records WHERE k=?',(bytes.fromhex(keys['n0']),));db.commit();db.close()
v=c.call(path,'build',context=o['context'])['result'];assert v['executed']==0 and v['cache_hits']==5
save(c.out/'summary.json',dict(status='negative-control-confirmed',incorrect_acceptance=True,calls=len(c.rows),missing_definition=keys['n0'],result=v))
