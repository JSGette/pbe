import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['n11a','n11p']);a=p.parse_args()
base=Path(a.root);parent='n10'+a.version[-1];dest=base/('namespace-prefix-source-'+a.version);shutil.copytree(base/('build-'+parent)/'source',dest)
q=dest/'src/namespace.rs';s=q.read_text()
def replace(old,new):
 global s
 assert s.count(old)==1,old;s=s.replace(old,new)
replace('fn validate(&self)->Result<()>{path_valid(&self.path)?;ensure!', 'fn validate(&self)->Result<()>{path_valid(&self.path)?;self.validate_metadata()}\n fn validate_metadata(&self)->Result<()>{ensure!')
helper=(HERE/'path_prefix.rs').read_text()
if a.version.endswith('p'):helper=helper.replace('-> Result<()> {','-> Result<()> {let _clock=crate::phase_trace::Scope::new(17);')
replace('fn symbols(path:&str)',helper+'\nfn symbols(path:&str)')
replace('let mut last=None;let mut previous="";','let mut last=None;let mut previous="";let mut paths=PathPrefixValidator::default();')
replace('for e in entries{e.validate()?;let key=e.key();','for e in entries{let common=previous.bytes().zip(e.path.bytes()).take_while(|(a,b)|a==b).count();paths.validate(&e.path,common)?;e.validate_metadata()?;let key=e.key();')
replace('  let common=previous.bytes().zip(e.path.bytes()).take_while(|(a,b)|a==b).count();let suffix=', '  let suffix=')
q.write_text(s,encoding='utf-8',newline='\n')
receipt=dict(parent='build-'+parent+'/source',version=a.version,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-prefix-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
