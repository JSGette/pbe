import argparse,hashlib,json,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True,choices=['cp0','cp1','cp2']);a=p.parse_args();base=Path(a.root);dest=base/('checkpoint-source-'+a.version);shutil.copytree(base/'build-n6a/source',dest);mode=int(a.version[-1])
def edit(name,old,new):
    p=dest/'src'/name;s=p.read_text();assert s.count(old)==1,(name,old);p.write_text(s.replace(old,new),encoding='utf-8',newline='\n')
shutil.copy2(HERE/'checkpoint_metrics.rs',dest/'src/checkpoint_metrics.rs')
(dest/'src/checkpoint_policy.rs').write_text((HERE/'checkpoint_policy.rs').read_text().replace('=MODE;',f'={mode};'),encoding='utf-8',newline='\n')
edit('main.rs','mod phase_trace;','mod phase_trace;\nmod checkpoint_metrics;')
edit('storage.rs','include!("arena.rs");','include!("arena.rs");\ninclude!("checkpoint_policy.rs");')
edit('arena.rs','ensure!(max==pages,"index already exceeds quota arena");Ok(())','ensure!(max==pages,"index already exceeds quota arena");crate::checkpoint_metrics::configure(db,total)?;Ok(())')
edit('arena.rs','  Ok(json!({"pack_bytes":packs,"metadata_bytes":metadata,"owned_file_bytes":packs+metadata,"charged_bytes":packs+metadata_reserve(total),"quota":total,"files":files}))','  let info=json!({"pack_bytes":packs,"metadata_bytes":metadata,"owned_file_bytes":packs+metadata,"charged_bytes":packs+metadata_reserve(total),"quota":total,"files":files});crate::checkpoint_metrics::observe(&info);Ok(info)')
edit('cas_store.rs','self.quota_admit(total,bytes,false)?;','let admission=self.quota_admit(total,bytes,false)?;')
edit('cas_store.rs','self.quota_checkpoint()?;crate::phase_trace::add(4,phase_clock);','self.cas_checkpoint_policy(total,&admission)?;crate::phase_trace::add(4,phase_clock);')
edit('namespace_api.rs','output["phase_trace"]=crate::phase_trace::value();Ok(output)','output["phase_trace"]=crate::phase_trace::value();output["checkpoint"]=crate::checkpoint_metrics::value(storage::CHECKPOINT_MODE);Ok(output)')
receipt=dict(parent='build-n6a/source',version=a.version,mode=mode,sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base/('checkpoint-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(dict(source=str(dest),files=len(receipt['sources']),mode=mode)))
