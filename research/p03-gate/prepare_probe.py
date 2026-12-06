"""Build-only qualification wrapper; storage.rs bytes are preserved exactly."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
p.add_argument('--parent', required=True)
p.add_argument('--version', required=True)
a = p.parse_args()
base = Path(a.root)
source = base / f'build-{a.parent}/source'
dest = base / f'p03-gate-source-{a.version}'
shutil.copytree(source, dest)
shutil.copy2(Path(__file__).with_name('probe.rs'), dest / 'src/probe.rs')
main = dest / 'src/main.rs'
s = main.read_text()
needle = 'match config["op"].as_str(){'
assert s.count(needle) == 1
s = 'mod probe;\n' + s.replace(needle, needle + 'Some("pack-probe")=>probe::run(&config),')
main.write_text(s, encoding='utf-8', newline='\n')
assert (source / 'src/storage.rs').read_bytes() == (dest / 'src/storage.rs').read_bytes()
receipt = dict(parent=a.parent, version=a.version, sources={p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
(base / f'p03-gate-source-{a.version}.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8', newline='\n')
print(json.dumps({'source':str(dest),'storage_sha256':receipt['sources']['src/storage.rs']}))
