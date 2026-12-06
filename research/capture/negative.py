import argparse
from model import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);p.add_argument('--fixed',action='store_true');a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host)
base=c.out/'fixture';base.mkdir();w=base/'workspace';w.mkdir();(w/'source').mkdir();(w/'source/f').write_bytes(b'leaf')
deep='/'.join(['d']*63);(w/deep).mkdir(parents=True);store=base/'cas';c.call(store,'init',quota=128*MiB)
v=c.call(store,'capture',workspace=str(w),snapshot_format='v2')['result'];head=new_head(c,store,v['snapshot'])
ops=[dict(op='rename',path='source',to=deep+'/moved')]
v=c.call(store,'source-edit',head='main',base=head['snapshot'],generation=head['generation'],edits=ops,expect=2 if a.fixed else 0)
if a.fixed:
    assert 'rename supports files only' in v['value']['error']
    assert c.call(store,'source-head',head='main')['result']==head
else:
    root=v['result']['snapshot'];v=c.call(store,'query',snapshot=root,name=deep+'/moved/f',expect=2);assert 'unsafe/unsupported snapshot path' in v['value']['error']
save(c.out/'summary.json',dict(status='pass' if a.fixed else 'negative-control-confirmed',case='directory-rename-could-publish-unreadable-depth65',fixed=a.fixed,calls=len(c.rows)))
