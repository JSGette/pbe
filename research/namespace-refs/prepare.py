import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',default='n9a',choices=['n9a']);a=p.parse_args();base=Path(a.root);dest=base/('namespace-refs-source-'+a.version);shutil.copytree(base/'build-n8b/source',dest)
kind='ns-page-fc2048-r64';snap='namespace/radix-fc-v2/2048/refs64'
def edit(name,old,new):
    p=dest/'src'/name;s=p.read_text();assert s.count(old)==1,(name,old);p.write_text(s.replace(old,new),encoding='utf-8',newline='\n')
p=dest/'src/namespace.rs';s=p.read_text();start=s.index('// Included in namespace');end=s.index('#[derive(Default)]pub struct Stats',start)
s=s[:start]+(HERE/'ref_codec.rs').read_text()+'\n'+s[end:]
s=s.replace('"ns-page-fc2048"',f'"{kind}"').replace('namespace/radix-fc-v1/2048',snap)
s=s.replace('pub struct Stats{reads:u64,','pub struct Stats{ref_reads:u64,reads:u64,').replace('json!({"page_reads":self.reads,','json!({"ref_page_reads":self.ref_reads,"page_reads":self.reads,')
s=s.replace('if let Some(r)=leaf(&entries)?{done.push(Link{id:self.stage(r)?','if let Some(r)=leaf(&entries)?{done.push(Link{id:self.stage_leaf(r)?')
s=s.replace('if let Some(r)=leaf(&es)?{return Ok(Some(Link{id:self.stage(r)?','if let Some(r)=leaf(&es)?{return Ok(Some(Link{id:self.stage_leaf(r)?')
s=s.replace('self.stage(leaf(&[])?.unwrap())','self.stage_leaf(leaf(&[])?.unwrap())')
old='decode(&r)}';new='''decode(&r,|id|{self.stats.ref_reads+=1;let r=if let Some(r)=self.pending.get(id){r.clone()}else{load(self.s,id,REF_KIND)?};Ok(r)})}
 fn stage_leaf(&mut self,leaf:LeafRecords)->Result<Vec<u8>>{for r in leaf.aux{self.stage(r)?;}self.stage(leaf.page)}'''
assert s.count(old)==1;s=s.replace(old,new);p.write_text(s,encoding='utf-8',newline='\n')
edit('namespace_batch.rs','self.stage(leaf(&[])?.unwrap())','self.stage_leaf(leaf(&[])?.unwrap())')
edit('namespace_api.rs','load(tx.s,&root,"ns-page-fc2048")',f'load(tx.s,&root,"{kind}")')
edit('forest.rs','root.data==b"namespace/radix-fc-v1/2048"',f'root.data==b"{snap}"')
receipt=dict(parent='build-n8b/source',version=a.version,leaf_cap=2048,ref_chunk=64,page_kind=kind,snapshot=snap,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-refs-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
