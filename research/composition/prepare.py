import argparse,hashlib,json,re,shutil
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);a=p.parse_args()
base=Path(a.root);dest=base/('composition-source-'+a.version);shutil.copytree(base/'build-v9/source',dest)
main=dest/'src/main.rs';text=main.read_text(encoding='utf-8');old='Some("p04")=>p04::run(&config),';assert text.count(old)==1
main.write_text('#![allow(dead_code)]\nmod composition;\n'+text.replace(old,old+'Some("composition")=>composition::run(&config),'),encoding='utf-8',newline='\n')
path=dest/'src/storage.rs';text=path.read_text(encoding='utf-8');old='["records","edges","waits","bindings"]';assert text.count(old)==1
text=text.replace(old,'["cas_records","cas_edges","cas_waits","cas_bindings"]')+'\ninclude!("arena.rs");\ninclude!("cas_store.rs");\n';path.write_text(text,encoding='utf-8',newline='\n')
path=dest/'src/evaluator.rs';text=path.read_text(encoding='utf-8');old='self.db.execute_batch("COMMIT")?;';assert text.count(old)==3
text=text.replace(old,old+'crate::composition::checkpoint(&self.db)?;')+'\ninclude!("eval_bridge.rs");\n';path.write_text(text,encoding='utf-8',newline='\n')
arena=(HERE.parent/'quota/quota_storage.rs').read_text(encoding='utf-8')
arena=arena.replace('pub const META_RESERVE:u64=8<<20;','pub fn metadata_reserve(total:u64)->u64{total/4}')
arena=arena.replace('quota_configure(&self)','quota_configure(&self,total:u64)')
arena=arena.replace('let max:i64=db.query_row("PRAGMA max_page_count=512",[],|r|r.get(0))?;ensure!(max==512,','let pages=(metadata_reserve(total)/4/4096)as i64;let max:i64=db.query_row(&format!("PRAGMA max_page_count={pages}"),[],|r|r.get(0))?;ensure!(max==pages,')
arena=arena.replace('META_RESERVE','metadata_reserve(total)').replace('total>=16<<20','total>=32<<20')
(dest/'src/arena.rs').write_text(arena,encoding='utf-8',newline='\n')
for name in ['composition.rs','cas_store.rs','eval_bridge.rs']:shutil.copy2(HERE/name,dest/'src'/name)
receipt={'parent':'build-v9/source + q4 quota extension','sources':{p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()}}
(base/('composition-source-'+a.version+'.json')).write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'source':str(dest),'files':len(receipt['sources'])}))
