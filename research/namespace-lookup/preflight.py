import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);builds={};quals={}
for v in ['n6a','n11a','n11p','n12a','n12q2']:
 b=json.loads((base/f'build-{v}/build.json').read_text());assert b['status']=='pass' and sha(b['binary']['path'])==b['binary']['sha256']
 assert all(sha(base/f'build-{v}/source'/p)==s for p,s in b['sources'].items());builds[v]=b
for v in ['n6a','n11a','n12a']:
 prefix='namespace-refs' if v=='n6a' else 'namespace-prefix' if v=='n11a' else 'namespace-lookup';q=base/f'{prefix}-{a.host}-{v}-qualification';complete=json.loads((q/'complete.json').read_text());assert complete['status']=='pass'
 assert json.loads((q/'provenance.json').read_text())['binary_sha256']==builds[v]['binary']['sha256'];quals[v]=dict(path=str(q),complete_sha256=sha(q/'complete.json'),**complete)
old=builds['n11a']['sources'];new=builds['n12a']['sources'];assert old.keys()==new.keys();changed=[p for p in old if old[p]!=new[p]];assert changed==['src/namespace.rs']
oldtext=(base/'build-n11a/source/src/namespace.rs').read_text();i=oldtext.index('fn decode(');j=oldtext.index('\n#[derive(Default)]',i)
newtext=(base/'build-n12a/source/src/namespace.rs').read_text();assert newtext==oldtext[:i]+(HERE/'decode.rs').read_text()+'\n'+oldtext[j:]
probe=(base/'build-n12q2/source/src/namespace.rs').read_text();assert probe.startswith(newtext) and oldtext[i:j].replace('fn decode(','fn old_decode(',1) in probe
assert json.loads((base/f'namespace-lookup-{a.host}-probe-v2/complete.json').read_text())['status']=='pass'
free=shutil.disk_usage(base).free;assert free>12*(1<<30)
value=dict(status='pass',host=a.host,binaries={v:b['binary']['sha256'] for v,b in builds.items()},qualification=quals,changed_native_files=changed,free_bytes=free,decode_sha256=sha(HERE/'decode.rs'),protocol_sha256=sha(HERE/'PROTOCOL.md'))
(base/f'namespace-lookup-{a.host}-preflight.json').write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n');print(json.dumps(value))
