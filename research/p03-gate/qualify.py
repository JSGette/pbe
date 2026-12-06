"""Independent pack bounds/bytes differential, including empty records and live edits."""
import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'g2suite'))
from runner import Runner

def digest(b):
    return hashlib.sha256(b).hexdigest()

def loc(data, offset=0, generation=0, length=None):
    return struct.pack('<IQI', generation, offset, len(data) if length is None else length) + hashlib.sha256(data).digest()

p = argparse.ArgumentParser()
p.add_argument('--root', required=True)
p.add_argument('--host', required=True)
a = p.parse_args()
base = Path(a.root)
out = base / 'p03-gate-qualification2'
out.mkdir(exist_ok=False)
data = bytes(range(32))
cases = []

def case(name, pack, locator, expected, generation=0, actions=None):
    cases.append(dict(name=name, pack=pack, locator=locator, expected=expected,
                      generation=generation, actions=actions or []))

for n in [0, 1, 31, 32, 1 << 20]:
    b = (data * ((n + 31) // 32))[:n]
    case(f'valid-{n}', b, loc(b), b)
case('valid-empty-eof', data, loc(b'', 32), b'')
case('valid-empty-interior', data, loc(b'', 16), b'')
case('valid-old-generation', data, loc(data, generation=1), data, generation=1)
case('append-after-open', b'', loc(data), data, actions=[dict(generation=0, append=list(data))])
for n in [0, 1, 31]:
    case(f'truncated-{n}', data[:n], loc(data), None)
case('offset-past-eof', data, loc(data, 32), None)
case('empty-past-eof', data, loc(b'', 33), None)
case('offset-overflow', data, loc(data, (1 << 64) - 16), None)
case('offset-huge-no-overflow', data, loc(b'x', (1 << 64) - 2), None)
case('oversized-length', data, loc(data, length=(1 << 20) + 1), None)
case('locator-short', data, loc(data)[:-1], None)
case('locator-long', data, loc(data) + b'\0', None)
case('checksum-corrupt', bytes([255]) + data[1:], loc(data), None)
case('empty-checksum-corrupt', data, loc(b'')[:-1] + bytes([loc(b'')[-1] ^ 1]), None)
case('missing-old-generation', data, loc(data, generation=1), None)
case('missing-max-generation', data, loc(data, generation=(1 << 32) - 1), None)
case('truncate-after-open', data, loc(data), None, actions=[dict(generation=0, truncate=1)])
assert len(cases) == 24
rows = []
builds = {}
for version, parent in [('pgq0b', 'v9'), ('pgq1a', 'pg1')]:
    build = json.loads((base / f'build-{version}/build.json').read_text())
    assert digest(Path(build['binary']['path']).read_bytes()) == build['binary']['sha256']
    assert (base / f'build-{version}/source/src/storage.rs').read_bytes() == (base / f'build-{parent}/source/src/storage.rs').read_bytes()
    builds[version] = build
    r = Runner(build['binary']['path'], out / f'native-{version}')
    for kind in ['sqlite', 'rocks']:
        for c in cases:
            path = out / f'{version}-{kind}-{c["name"]}'
            path.mkdir()
            pack = path / f'pack-{c["generation"]:08}.dat'
            with pack.open('wb') as f:
                f.write(c['pack']); f.flush(); os.fsync(f.fileno())
            cfg = dict(op='pack-probe', backend=kind, path=str(path), locator=list(c['locator']), actions=c['actions'])
            row = r.call(cfg)
            value = row['value']['result']
            expected = None if c['expected'] is None else dict(bytes=len(c['expected']), sha256=digest(c['expected']))
            assert value['accepted'] == (expected is not None), (c['name'], value)
            if expected is not None:
                assert {k:value[k] for k in expected} == expected
            rows.append(dict(version=version, backend=kind, case=c['name'], config=cfg,
                             fixture=dict(bytes=len(c['pack']), sha256=digest(c['pack']), generation=c['generation']), expected=expected, **row))
print(json.dumps({'status':'pass','host':a.host,'cases':len(rows)}))
(out / 'result.json').write_text(json.dumps(dict(status='pass',host=a.host,builds=builds,rows=rows),indent=2),encoding='utf-8')
