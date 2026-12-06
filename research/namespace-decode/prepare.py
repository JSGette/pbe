import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['n9p','n10a','n10p']);a=p.parse_args();base=Path(a.root);dest=base/('namespace-decode-source-'+a.version)
shutil.copytree(base/'build-n9a/source',dest)
if a.version.startswith('n10'):
    q=dest/'src/source_validation.rs';s=q.read_text();i=s.index('fn components(');s=(HERE/'name_validator.rs').read_text()+'\n'+s[i:];q.write_text(s,encoding='utf-8',newline='\n')
if a.version.endswith('p'):
    q=dest/'src/namespace.rs';s=q.read_text()
    def replace(old,new):
        global s
        assert s.count(old)==1,old;s=s.replace(old,new)
    replace('pub fn path_valid(path:&str)->Result<()>{','pub fn path_valid(path:&str)->Result<()>{let _clock=crate::phase_trace::Scope::new(17);')
    replace('fn leaf(entries:&[Entry])->Result<Option<LeafRecords>>{','fn leaf(entries:&[Entry])->Result<Option<LeafRecords>>{let _clock=crate::phase_trace::Scope::new(16);')
    replace(' let mut blobs:Vec<_>=',' let refs_clock=Instant::now();let mut blobs:Vec<_>=')
    replace(' let mut data=vec![if indirect',' crate::phase_trace::add(18,refs_clock);let entries_clock=Instant::now();let mut data=vec![if indirect')
    replace(' if data.len()>PAYLOAD{return Ok(None)}Ok(Some(LeafRecords',' crate::phase_trace::add(19,entries_clock);if data.len()>PAYLOAD{return Ok(None)}Ok(Some(LeafRecords')
    replace('fn decode(r:&Record,mut read_ref:impl FnMut(&[u8])->Result<Record>)->Result<Page>{','fn decode(r:&Record,mut read_ref:impl FnMut(&[u8])->Result<Record>)->Result<Page>{let _clock=crate::phase_trace::Scope::new(12);')
    replace('  let blobs=if indirect{','  let refs_clock=Instant::now();let blobs=if indirect{')
    replace('  let mut entries=Vec::new();let mut previous=Vec::new();','  crate::phase_trace::add(13,refs_clock);let entries_clock=Instant::now();let mut entries=Vec::new();let mut previous=Vec::new();')
    replace('  let canonical=leaf(&entries)?.context("Corrupt: leaf bounds")?;','  crate::phase_trace::add(14,entries_clock);let canonical_clock=Instant::now();let canonical=leaf(&entries)?.context("Corrupt: leaf bounds")?;')
    replace('"Corrupt: noncanonical leaf");Page::Leaf(entries)','"Corrupt: noncanonical leaf");crate::phase_trace::add(15,canonical_clock);Page::Leaf(entries)')
    q.write_text(s,encoding='utf-8',newline='\n')
    q=dest/'src/phase_trace.rs';s=q.read_text().replace('const N:usize=12;','const N:usize=20;').replace('"store_close"];','"store_close","decode_total","decode_refs","decode_entries","decode_canonical","leaf_total","path_validation","leaf_refs","leaf_entries"];');q.write_text(s,encoding='utf-8',newline='\n')
receipt=dict(parent='build-n9a/source',version=a.version,optimized=a.version.startswith('n10'),profiled=a.version.endswith('p'),sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-decode-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
