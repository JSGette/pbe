import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['n6a','n7a','n8a','n8b']);a=p.parse_args();base=Path(a.root);dest=base/('namespace-layout-source-'+a.version);shutil.copytree(base/'build-n5/source',dest)
def edit(name,old,new):
    p=dest/'src'/name;s=p.read_text();assert s.count(old)==1,(name,old);p.write_text(s.replace(old,new),encoding='utf-8',newline='\n')
shutil.copy2(HERE/'phase_trace.rs',dest/'src/phase_trace.rs')
edit('main.rs','#![allow(dead_code)]','#![allow(dead_code)]\nmod phase_trace;')
edit('indexed_put.rs',' let prepared=',' let _put_clock=crate::phase_trace::Scope::new(0);let phase_clock=Instant::now();\n let prepared=')
edit('indexed_put.rs',' let mut indices=',' crate::phase_trace::add(1,phase_clock);let phase_clock=Instant::now();\n let mut indices=')
edit('indexed_put.rs',' s.cas_publish(&rows,&extra,q)',' crate::phase_trace::add(2,phase_clock);s.cas_publish(&rows,&extra,q)')
edit('cas_store.rs','  ensure!(!self.quota_pending()?,','  let phase_clock=Instant::now();ensure!(!self.quota_pending()?,')
edit('cas_store.rs','self.quota_admit(total,bytes,false)?;self.quota_checkpoint()?;','self.quota_admit(total,bytes,false)?;crate::phase_trace::add(3,phase_clock);let phase_clock=Instant::now();self.quota_checkpoint()?;crate::phase_trace::add(4,phase_clock);')
edit('storage.rs','self.pack.write_all(&packed)?;fault("after_pack_write");self.pack.sync_all()?;fault("after_pack_sync");changes.extend_from_slice(extra);self.backend.apply(&changes)?;', 'let phase_clock=Instant::now();self.pack.write_all(&packed)?;crate::phase_trace::add(5,phase_clock);fault("after_pack_write");let phase_clock=Instant::now();self.pack.sync_all()?;crate::phase_trace::add(6,phase_clock);fault("after_pack_sync");changes.extend_from_slice(extra);let phase_clock=Instant::now();self.backend.apply(&changes)?;crate::phase_trace::add(7,phase_clock);')
edit('storage.rs','fault("before_index_commit");tx.commit()?;','fault("before_index_commit");let phase_clock=Instant::now();tx.commit()?;crate::phase_trace::add(8,phase_clock);')
edit('namespace_api.rs','let mut root;','let mut root;let work_clock=Instant::now();')
edit('namespace_api.rs','  tx.publish(root,head.map(|name|(name,expected)))?','  crate::phase_trace::add(9,work_clock);let publish_clock=Instant::now();let published=tx.publish(root,head.map(|name|(name,expected)))?;crate::phase_trace::add(10,publish_clock);published')
old=' Ok(json!({"result":result,"inventory":s.quota_inventory(q)?,"recovery":recovery,"open_ns":open_ns,"pack_read_bytes":s.pack_read_bytes,"memory":s.backend.memory()?}))'
new=' let mut output=json!({"result":result,"inventory":s.quota_inventory(q)?,"recovery":recovery,"open_ns":open_ns,"pack_read_bytes":s.pack_read_bytes,"memory":s.backend.memory()?});let close_clock=Instant::now();drop(s);crate::phase_trace::add(11,close_clock);output["phase_trace"]=crate::phase_trace::value();Ok(output)'
edit('namespace_api.rs',old,new)
old='  }else if let Some(depth)=c["depth"].as_u64()'
new='''  }else if c["ladder"]==true{let depth=n(c,"depth",1024)as usize;ensure!((2..=1024).contains(&depth),"ladder depth");let mut es=Vec::new();for i in 1..depth{let path=vec!["d";i].join("/");es.push(namespace::Entry{path:path.clone(),kind:1,executable:false,blob:None});let data=format!("ladder-{}",if c["unique"]==true{i}else{i%4});let blob=tx.blob(data.into_bytes())?;es.push(namespace::Entry{path:format!("{path}/f"),kind:0,executable:false,blob:Some(blob)});}es.sort_by_key(|e|e.path.to_ascii_lowercase());root=tx.build(es.len(),&|i|es[i].clone())?;
  }else if let Some(depth)=c["depth"].as_u64()'''
edit('namespace_api.rs',old,new)
if a.version!='n6a':
    cap=128 if a.version=='n7a' else 2048;kind=f'ns-page-fc{cap}';snap=f'namespace/radix-fc-v1/{cap}'
    p=dest/'src/namespace.rs';s=p.read_text();start=s.index('fn leaf(');end=s.index('#[derive(Default)]pub struct Stats',start)
    s=s[:start]+(HERE/'fc_codec.rs').read_text()+'\n'+s[end:];s=s.replace('const LEAF:usize=128;',f'const LEAF:usize={cap};\nconst PAGE_KIND:&str="{kind}";').replace('"ns-page"',f'"{kind}"').replace('namespace/radix-v1',snap);p.write_text(s,encoding='utf-8',newline='\n')
    edit('namespace_api.rs','load(tx.s,&root,"ns-page")',f'load(tx.s,&root,"{kind}")')
    edit('forest.rs','root.data==b"namespace/radix-v1"',f'root.data==b"{snap}"')
    edit('namespace_batch.rs','3+survivors*(5+(prefix.len()/2)as u64)','3+survivors*7')
for name in ['storage.rs','cas_store.rs']:
    p=dest/'src'/name;s=p.read_text();p.write_text(s.replace('phase_clock=Instant::now()','phase_clock=std::time::Instant::now()'),encoding='utf-8',newline='\n')
receipt=dict(parent='build-n5/source',version=a.version,trace=True,leaf_cap=2048 if a.version.startswith('n8') else 128,front_coded=a.version!='n6a',sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('namespace-layout-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
