"""P04 qualification of the frozen native exact path; no engine changes."""
import argparse, datetime, hashlib, json, os, random, shutil, sqlite3, struct, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'research/slice'))
from measure import Runner, sha


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def identity(kind, data, refs):
    h = hashlib.sha256(b'PBE/native-slice/record/v1\0')
    for data_part in (kind.encode(), data):
        h.update(struct.pack('<Q', len(data_part))); h.update(data_part)
    h.update(struct.pack('<Q', len(refs)))
    for ref in refs: h.update(ref.encode())
    return h.hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8', newline='\n')


class Study:
    def __init__(self, a):
        self.a = a; self.scratch = Path(a.scratch).resolve(); self.out = Path(a.output).resolve()
        self.scratch.mkdir(parents=True, exist_ok=False); self.out.mkdir(parents=True, exist_ok=False)
        self.tmp = self.scratch / 'tmp'; self.tmp.mkdir()
        os.environ['SQLITE_TMPDIR'] = str(self.tmp)
        os.environ['TMP'] = os.environ['TEMP'] = str(self.tmp)
        self.db = self.scratch / 'graph.db'
        build_path = Path(a.build).resolve(); build = json.loads(build_path.read_text(encoding='utf-8'))
        assert build['status'] == 'pass'
        binary = Path(build['normal']['worker']['path'])
        assert sha(binary) == build['normal']['worker']['sha256']
        self.exe = self.scratch / binary.name; shutil.copy2(binary, self.exe)
        assert sha(self.exe) == sha(binary)
        shutil.copytree(build_path.parent, self.out / 'frozen-build')
        self.sources = {}
        for path in [Path(__file__), HERE / 'PROTOCOL.md', ROOT / 'research/slice/measure.py']:
            digest = sha(path); dest = self.out / 'sources' / digest / path.name
            dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(path.read_bytes())
            self.sources[str(path.relative_to(ROOT)).replace('\\', '/')] = digest
        self.data = {'status': 'running', 'pilot': a.pilot, 'host': a.host,
            'sources': self.sources, 'build_receipt_sha256': sha(build_path),
            'binary_sha256': sha(self.exe), 'sqlite_generator_version': sqlite3.sqlite_version,
            'scratch': str(self.scratch), 'cache_policy': 'OS cache uncontrolled',
            'depths': [1, 10, 1000] if a.pilot else [1, 1000, 1000000],
            'inventory_unrelated': [0, 1000] if a.pilot else [0, 10000000, 100000000],
            'samples_per_arm': 3 if a.pilot else 100, 'roots': {}, 'phases': [], 'negatives': []}
        self.runner = Runner(self.exe, self.out / 'native')
        self.save(); self.log('study_start', free_bytes=shutil.disk_usage(self.scratch).free)

    def save(self): write(self.out / 'result.json', self.data)

    def log(self, action, **fields):
        row = {'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'action': action, **fields}
        with (self.out / 'preparation.jsonl').open('a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(row) + '\n'); f.flush(); os.fsync(f.fileno())
        print(json.dumps(row), flush=True)

    def connect(self, path=None):
        db = sqlite3.connect(path or self.db)
        db.executescript('PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA foreign_keys=ON;'
                         'PRAGMA mmap_size=0; PRAGMA cache_size=-262144; PRAGMA temp_store=FILE;')
        return db

    def check_space(self, minimum=8 * 2**30):
        free = shutil.disk_usage(self.scratch).free
        if free < minimum: raise RuntimeError(f'insufficient SSD space: {free} < {minimum}')

    def seed(self):
        self.runner.call(['counts', '--db', self.db])
        db = self.connect(); start = time.perf_counter_ns()
        context_data = canonical({'schema': 'g2-synthetic-context/v1', 'profile': 'sealed'})
        context = identity('context', context_data, [])
        db.execute('INSERT INTO records VALUES (?,?,?,?)', (context, 'context', context_data, b'[]')); db.commit()
        self.data['context'] = context
        child = None; maximum = max(self.data['depths'])
        for base in range(0, maximum, 10000):
            self.check_space()
            with db:
                for i in range(base, min(base + 10000, maximum)):
                    payload = struct.pack('<Q', i); refs = [child] if child else []
                    ident = identity('g2-chain', payload, refs)
                    db.execute('INSERT INTO records VALUES (?,?,?,?)', (ident, 'g2-chain', payload, canonical(refs)))
                    if child: db.execute('INSERT INTO edges VALUES (?,0,?)', (ident, child))
                    child = ident
                    if i + 1 in self.data['depths']:
                        label = '//:depth-' + str(i + 1)
                        value = {'schema': 'filegroup-root/v1', 'context': context, 'label': label, 'node': child}
                        raw = canonical(value); refs = [child, context]; root = identity('target', raw, refs)
                        db.execute('INSERT INTO records VALUES (?,?,?,?)', (root, 'target', raw, canonical(refs)))
                        db.executemany('INSERT INTO edges VALUES (?,?,?)', [(root, j, x) for j, x in enumerate(refs)])
                        db.execute('INSERT INTO bindings VALUES (?,?,?,1)', (context, label, root))
                        self.data['roots'][str(i + 1)] = {'id': root, 'value': value, 'refs': refs}
            if base % 100000 == 0: self.log('chain_batch', completed=min(base + 10000, maximum))
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)'); db.close()
        self.data['seed_ns'] = time.perf_counter_ns() - start; self.save()
        self.log('chain_complete', nodes=maximum, elapsed_ns=self.data['seed_ns'])

    def unrelated(self, lower, upper):
        self.check_space(80 * 2**30 if upper == 100000000 else 8 * 2**30)
        # A separate append-only staging DB permits disk sorting before insertion
        # into the exact native WITHOUT ROWID schema. Retained as fixture evidence.
        stage = self.scratch / f'stage-{lower}-{upper}.db'; db = self.connect(stage)
        db.execute('CREATE TABLE raw(id TEXT,kind TEXT,data BLOB,refs BLOB)'); db.commit()
        started = time.perf_counter_ns()
        def rows(base, end):
            for i in range(base, end):
                payload = struct.pack('<Q', i) + hashlib.sha256(struct.pack('<Q', i)).digest()[:24]
                yield identity('g2-unrelated', payload, []), 'g2-unrelated', payload, b'[]'
        for base in range(lower, upper, 100000):
            self.check_space()
            with db: db.executemany('INSERT INTO raw VALUES (?,?,?,?)', rows(base, min(base + 100000, upper)))
            if (base - lower) % 1000000 == 0: self.log('unrelated_stage_batch', completed=min(base + 100000, upper), target=upper)
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)'); db.close()
        self.log('unrelated_stage_ready', lower=lower, upper=upper, elapsed_ns=time.perf_counter_ns()-started)
        db = self.connect(); db.execute('ATTACH DATABASE ? AS staging', (str(stage),))
        latest = [time.monotonic()]
        def progress():
            if time.monotonic() - latest[0] > 30:
                self.check_space(); self.log('unrelated_sorted_import_progress', target=upper)
                latest[0] = time.monotonic()
            return 0
        db.set_progress_handler(progress, 1000000)
        with db: db.execute('INSERT INTO records SELECT * FROM staging.raw ORDER BY id')
        db.set_progress_handler(None, 0); db.execute('DETACH DATABASE staging')
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)'); db.close()
        self.log('unrelated_complete', lower=lower, upper=upper, elapsed_ns=time.perf_counter_ns()-started)

    def exact(self, depth, command='exact', count=None, expect=0, context=None, label=None):
        root = self.data['roots'][str(depth)]
        args = [command, '--db', self.db, '--context', context or self.data['context'],
                '--label', label or root['value']['label']]
        if count is not None: args += ['--count', count]
        row = self.runner.call(args, expect=expect)
        if expect == 0:
            value = row['value']; assert value['result']['root'] == root['id']
            assert value['record_reads'] == (count or 1)
            assert value['source_host_access_attempts'] == value['result']['source_reads'] == 0
            for sample in value['samples']:
                access = sample['lookup']['sql_access']
                assert access['denied'] == 0
                assert set(access['reads']) <= {'records', 'bindings', 'leases'}
                assert set(access['writes']) <= {'leases'}
        return row

    def audit_fixture(self, unrelated):
        db = self.connect(); start = time.perf_counter_ns()
        counts = {t: db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ['records', 'edges', 'bindings', 'leases']}
        n = max(self.data['depths']); k = len(self.data['depths'])
        assert counts == {'records': n + 1 + k + unrelated, 'edges': n - 1 + 2*k, 'bindings': k, 'leases': 0}, counts
        assert db.execute('PRAGMA quick_check').fetchall() == [('ok',)]
        assert db.execute('PRAGMA foreign_key_check').fetchone() is None
        for root in self.data['roots'].values():
            kind, raw, refs = db.execute('SELECT kind,data,refs FROM records WHERE id=?', (root['id'],)).fetchone()
            assert identity(kind, raw, json.loads(refs)) == root['id'] and json.loads(raw) == root['value']
        sampled = random.Random(20261205).sample(range(unrelated), min(1000, unrelated))
        for i in sampled:
            payload = struct.pack('<Q', i) + hashlib.sha256(struct.pack('<Q', i)).digest()[:24]
            ident = identity('g2-unrelated', payload, [])
            assert db.execute('SELECT data,refs FROM records WHERE id=?', (ident,)).fetchone() == (payload, b'[]')
        controls = []
        for depth, root in self.data['roots'].items():
            begun = time.perf_counter_ns()
            size = db.execute('WITH RECURSIVE walk(id) AS (SELECT ? UNION ALL SELECT child FROM edges JOIN walk ON parent=walk.id) SELECT count(*) FROM walk', (root['value']['node'],)).fetchone()[0]
            assert size == int(depth)
            controls.append({'depth': int(depth), 'edge_walk_rows': size, 'elapsed_ns': time.perf_counter_ns()-begun})
        db.close(); self.log('fixture_audit', unrelated=unrelated, counts=counts, sampled_unrelated=len(sampled), elapsed_ns=time.perf_counter_ns()-start)
        return {'counts': counts, 'controls': controls, 'db_bytes': self.db.stat().st_size}

    def phase(self, unrelated):
        audit = self.audit_fixture(unrelated)
        rows = []; n = self.data['samples_per_arm']
        self.log('measurement_start', unrelated=unrelated)
        for sample in range(n):
            for depth in self.data['depths']:
                row = self.exact(depth); rows.append({'depth': depth, 'arm': 'restart', 'sample': sample, **row})
        for depth in self.data['depths']:
            row = self.exact(depth, 'warm', n); rows.append({'depth': depth, 'arm': 'warm', **row})
        self.data['phases'].append({'unrelated': unrelated, 'audit': audit, 'rows': rows})
        self.save(); self.log('measurement_complete', unrelated=unrelated, requests=len(rows))

    def negatives(self):
        depth = max(self.data['depths']); root = self.data['roots'][str(depth)]; key = root['id']
        for name, options in [('missing_context', {'context': '0'*64}), ('missing_label', {'label': '//:absent'})]:
            row = self.exact(depth, expect=1, **options); self.data['negatives'].append({'case': name, 'row': row})
        db = self.connect(); original = db.execute('SELECT * FROM records WHERE id=?', (key,)).fetchone(); db.close()
        for name in ['revoked', 'missing_root', 'corrupt_payload', 'wrong_type']:
            db = sqlite3.connect(self.db); db.execute('PRAGMA synchronous=FULL')
            with db:
                if name == 'revoked': db.execute('UPDATE bindings SET admitted=0 WHERE root=?', (key,))
                elif name == 'missing_root': db.execute('DELETE FROM records WHERE id=?', (key,))
                elif name == 'corrupt_payload': db.execute('UPDATE records SET data=? WHERE id=?', (b'corrupt', key))
                else: db.execute('UPDATE records SET kind=? WHERE id=?', ('wrong', key))
            db.close(); self.log('fault_injected', case=name, root=key)
            row = self.exact(depth, expect=1); self.data['negatives'].append({'case': name, 'row': row})
            db = sqlite3.connect(self.db)
            with db:
                db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?)', original)
                db.execute('UPDATE bindings SET admitted=1 WHERE root=?', (key,))
            db.close(); self.log('fault_restored', case=name)
            self.exact(depth)
        self.save()

    def run(self):
        self.seed(); lower = 0
        for upper in self.data['inventory_unrelated']:
            if upper: self.unrelated(lower, upper)
            self.phase(upper); lower = upper
        self.negatives()
        self.data['final_audit'] = self.audit_fixture(lower)
        self.data['status'] = 'pass'; self.save()
        self.log('study_complete', status='pass', db_bytes=self.db.stat().st_size)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--host', required=True)
    p.add_argument('--scratch', required=True); p.add_argument('--output', required=True)
    p.add_argument('--build', required=True); p.add_argument('--pilot', action='store_true')
    study = Study(p.parse_args())
    try: study.run()
    except BaseException as e:
        study.data['status'] = 'failed'; study.data['error'] = repr(e); study.save(); raise


if __name__ == '__main__': main()
