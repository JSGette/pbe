"""Exercise the adapted Q32 pack boundary using sealed 64KiB source blobs."""
import argparse
from common import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);path=c.out/'store';c.call(path,'init',quota=32*MiB);source=c.out/'source.txt';accepted=[]
for i in range(220):
    source.write_bytes(b'7'+b' '*(65534-i)+b'\n'+b' '*i)
    # Admission is deterministic from recorded lengths before this single writer.
    blob=ident('blob',source.read_bytes());plan=ident('plan',b'{"count":1,"shape":"chain"}',[blob]);ctx=ident('context',b'composition/v1',[plan]);packed=65536+21+17+4+len(b'{"count":1,"shape":"chain"}')+32+17+7+14+32
    used=sum(v for k,v in inventory(path)['files'].items() if k.startswith('pack-'));full=used+packed>12*MiB
    v=c.call(path,'seal',source=str(source),count=1,expect=2 if full else 0)
    if full:
        assert 'total pack capacity' in v['value']['error'];break
    assert v['result']['context']==ctx.hex();accepted.append(ctx.hex())
else:raise AssertionError('pack boundary not reached')
source.unlink();before=inventory(path);catalog=verify_catalog(path);assert catalog['records']==3*len(accepted)
for ctx in accepted:c.call(path,'unbind',context=ctx,label='//:context')
gc=c.call(path,'logical-gc');assert gc['result']['removed']==catalog['records'];c.call(path,'relocate');c.call(path,'gc');assert verify_catalog(path)['records']==0
source.write_bytes(b'7\n');o=oracle('chain',1);c.call(path,'seal',source=str(source),count=1);source.unlink();c.call(path,'build',context=o['context']);v=c.call(path,'exact',context=o['context'])['result'];assert v['value']==7
save(c.out/'summary.json',dict(status='pass',accepted_seals=len(accepted),before=before,after=inventory(path),calls=len(c.rows),catalog=verify_catalog(path)))
