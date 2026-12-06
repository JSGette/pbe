import argparse
from model import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host)
base=c.out/'fixture';base.mkdir();w=base/'workspace';w.mkdir();deep='/'.join(['d']*63);(w/deep).mkdir(parents=True);(w/deep/'f').write_bytes(b'old');store=base/'cas';c.call(store,'init',quota=128*MiB)
v=c.call(store,'capture',workspace=str(w),snapshot_format='v2')['result'];head=new_head(c,store,v['snapshot']);before=verify_catalog(store)
v=c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=[write_op(deep+'/f',bytes([i])) for i in range(16)],expect=2)
assert 'edit staging bound' in v['value']['error']
assert c.call(store,'source-head',head='main')['result']==head and verify_catalog(store)==before
v=c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=[write_op(deep+'/f',b'x')],padding='x'*(1<<20),expect=2)
assert 'config byte bound' in v['value']['error'];assert c.call(store,'source-head',head='main')['result']==head
save(c.out/'summary.json',dict(status='pass',cases=2,calls=len(c.rows),scope='staged record cap and oversized request rejected without head/catalog mutation'))
