"""One read-path change from immutable v9; no diagnostic timers."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
a = p.parse_args()
base = Path(a.root)
dest = base / 'p03-gate-source-pg1'
shutil.copytree(base / 'build-v9/source', dest)
path = dest / 'src/storage.rs'
s = path.read_text()
old = 'ensure!(off.checked_add(len as u64).is_some_and(|end|end<=file.metadata().map(|m|m.len()).unwrap_or(0)),"Corrupt: pack bounds");'
new = '''// Exact reads prove bounds for nonempty records without per-record metadata.
  // Empty records still need an EOF check; never cache length across publishers.
  let end=off.checked_add(len as u64).context("Corrupt: pack bounds overflow")?;
  if len==0{ensure!(end<=file.metadata()?.len(),"Corrupt: pack bounds");}'''
assert s.count(old) == 1
s = s.replace(old, new)
old = 'ensure!(n>0,"Unavailable: short pack read");'
assert s.count(old) == 1
s = s.replace(old, 'ensure!(n>0,"Corrupt: pack bounds (short read)");')
path.write_text(s, encoding='utf-8', newline='\n')
receipt = dict(parent='build-v9/source', version='pg1', sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base / 'p03-gate-source-pg1.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(dict(source=str(dest),files=len(receipt['sources']))))
