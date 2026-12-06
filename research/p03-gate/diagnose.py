"""Frozen full-read cost attribution; immutable binaries, serial samples."""
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'g2suite'))
from runner import Runner


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(8 << 20):
            h.update(chunk)
    return h.hexdigest()


def oracle(count, inventory, seed):
    total = 0
    for _ in range(count):
        seed = (seed * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
        total = (total + seed % inventory) & ((1 << 64) - 1)
    return total


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', required=True)
    p.add_argument('--host', required=True)
    a = p.parse_args()
    base = Path(a.root)
    out = base / 'p03-gate-diagnostic'
    out.mkdir(exist_ok=False)
    os.environ.pop('PBE_ROCKS_BLOOM', None)
    builds = {v: json.loads((base / f'build-{v}/build.json').read_text()) for v in ['v9', 'pg0']}
    for b in builds.values():
        assert sha(Path(b['binary']['path'])) == b['binary']['sha256']
    for path in [Path(__file__), HERE / 'PROTOCOL.md']:
        shutil.copy2(path, out / path.name)
    sources = {k: base / f'scale-v2/{k}-inventory' for k in ['sqlite', 'rocks']}
    needed = sum(p.stat().st_size for s in sources.values() for p in s.rglob('*') if p.is_file())
    assert shutil.disk_usage(base).free > needed + (4 << 30)
    copies = {}
    for kind, source in sources.items():
        dest = out / f'{kind}-inventory'
        shutil.copytree(source, dest)
        manifest = {}
        for path in source.rglob('*'):
            if path.is_file():
                rel = path.relative_to(source)
                digest = sha(path)
                assert sha(dest / rel) == digest
                manifest[rel.as_posix()] = {'bytes': path.stat().st_size, 'sha256': digest}
        copies[kind] = {'source': str(source), 'destination': str(dest), 'files': manifest}
        print(json.dumps({'copied_and_verified': kind, 'files': len(manifest)}), flush=True)
    (out / 'copies.json').write_text(json.dumps(copies, indent=2), encoding='utf-8')
    runners = {v: Runner(b['binary']['path'], out / f'native-{v}') for v, b in builds.items()}
    rows = []
    for block in range(3):
        for kind in (['sqlite', 'rocks'] if block % 2 == 0 else ['rocks', 'sqlite']):
            for op in ['read', 'index-read']:
                for version in (['v9', 'pg0'] if block % 2 == 0 else ['pg0', 'v9']):
                    for warmup in [True, False]:
                        cfg = dict(backend=kind, path=str(out / f'{kind}-inventory'), op=op,
                                   count=100000, inventory=100000000, distribution='uniform',
                                   seed=42 + block, budget_mib=256, sizes='32', version=0)
                        row = runners[version].call(cfg)
                        result = row['value']['result']
                        assert result['operations'] == result['verified'] == cfg['count'], result
                        assert result['details']['oracle_sum'] == oracle(cfg['count'], cfg['inventory'], cfg['seed'])
                        item = dict(block=block, backend=kind, op=op, version=version, warmup=warmup, config=cfg, **row)
                        rows.append(item)
                        with (out / 'rows.jsonl').open('a', encoding='utf-8') as f:
                            f.write(json.dumps(item) + '\n')
                        print(json.dumps({'block': block, 'backend': kind, 'op': op, 'version': version,
                                          'warmup': warmup, 'reads_per_second': cfg['count'] * 1e9 / result['wall_ns']}), flush=True)
    assert len(rows) == 48
    (out / 'result.json').write_text(json.dumps({'status': 'pass', 'host': a.host, 'builds': builds, 'rows': rows}, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'pass', 'host': a.host, 'rows': len(rows)}), flush=True)


if __name__ == '__main__':
    main()
