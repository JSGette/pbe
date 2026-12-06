import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['n12a','n12q','n12q2']);a=p.parse_args();base=Path(a.root)
dest=base/('namespace-lookup-source-'+a.version);shutil.copytree(base/'build-n11a/source',dest)
q=dest/'src/namespace.rs';s=q.read_text();i=s.index('fn decode(');j=s.index('\n#[derive(Default)]',i);old=s[i:j]
s=s[:i]+(HERE/'decode.rs').read_text()+'\n'+s[j:]
if a.version.startswith('n12q'):
 s+='\n'+old.replace('fn decode(','fn old_decode(',1)+'\n'+(HERE/'probe.rs').read_text()
 api=dest/'src/namespace_api.rs';v=api.read_text();needle='pub fn namespace_run(c:&Value)->Result<Value>{';assert v.count(needle)==1
 v=v.replace(needle,needle+'\n if c["action"]=="codec-probe"{return namespace::codec_probe();}')
 api.write_text(v,encoding='utf-8',newline='\n')
q.write_text(s,encoding='utf-8',newline='\n')
receipt=dict(parent='build-n11a/source',version=a.version,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-lookup-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
