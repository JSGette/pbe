"""Disposable PBE research primitives. Python orchestration, not a native engine.

Each mechanism has a small explicit contract. No performance number from this
module is a claim about a Rust implementation or full Bazel compatibility.
"""
import contextlib
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import uuid


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(kind, data):
    tag = kind.encode("ascii")
    return hashlib.sha256(len(tag).to_bytes(4, "big") + tag +
                          len(data).to_bytes(8, "big") + data).hexdigest()


class Corrupt(Exception):
    pass


class Conflict(Exception):
    pass


class Store:
    """Single-writer SQLite reference, immutable bytes and root-level leases."""
    def __init__(self, path):
        self.path = Path(path)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA mmap_size=0")
        self.db.execute("PRAGMA cache_size=-8192")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, kind TEXT NOT NULL,
            data BLOB NOT NULL) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS edges(parent TEXT NOT NULL REFERENCES records(id),
            ordinal INTEGER NOT NULL, child TEXT NOT NULL REFERENCES records(id),
            PRIMARY KEY(parent,ordinal)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS bindings(context TEXT NOT NULL,key TEXT NOT NULL,
            value TEXT NOT NULL REFERENCES records(id), admitted INTEGER NOT NULL,
            PRIMARY KEY(context,key)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS pins(lease TEXT PRIMARY KEY,
            value TEXT NOT NULL REFERENCES records(id)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS edges_child ON edges(child);
        CREATE INDEX IF NOT EXISTS bindings_value ON bindings(value);
        CREATE INDEX IF NOT EXISTS pins_value ON pins(value);
        """)
        self.reads = 0
        self.writes = 0
        self.counters = dict(freshness_checks=0, dep_edges_walked=0,
                             source_host_reads=0, dirty_updates=0,
                             child_refcount_updates=0)

    @contextlib.contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def put(self, kind, data, children=()):
        if not self.db.in_transaction:
            with self.transaction():
                return self.put(kind, data, children)
        ident = digest(kind, data)
        old = self.db.execute("SELECT kind,data FROM records WHERE id=?", (ident,)).fetchone()
        if old is not None:
            if old != (kind, data):
                raise Conflict("content-address collision")
            refs = tuple(r[0] for r in self.db.execute(
                "SELECT child FROM edges WHERE parent=? ORDER BY ordinal", (ident,)))
            if refs != tuple(children):
                raise Conflict("same bytes with different declared references")
            return ident
        # Record and all declared edges become visible in the same commit.
        for child in children:
            if self.db.execute("SELECT 1 FROM records WHERE id=?", (child,)).fetchone() is None:
                raise Corrupt("unsealed child")
        self.db.execute("INSERT INTO records VALUES (?,?,?)", (ident, kind, data))
        self.db.executemany("INSERT INTO edges VALUES (?,?,?)",
                            ((ident, i, child) for i, child in enumerate(children)))
        self.writes += 1
        return ident

    def get(self, ident, expected_kind=None):
        self.reads += 1
        row = self.db.execute("SELECT kind,data FROM records WHERE id=?", (ident,)).fetchone()
        if row is None:
            raise Corrupt("missing record")
        kind, data = row
        if digest(kind, data) != ident or (expected_kind and expected_kind != kind):
            raise Corrupt("record checksum/type mismatch")
        return data

    def bind(self, context, key, value):
        if not self.db.in_transaction:
            with self.transaction():
                return self.bind(context, key, value)
        old = self.db.execute("SELECT value FROM bindings WHERE context=? AND key=?",
                              (context, key)).fetchone()
        if old and old[0] != value:
            raise Conflict("exact binding cannot be overwritten")
        self.db.execute("INSERT OR IGNORE INTO bindings VALUES (?,?,?,1)",
                        (context, key, value))

    @contextlib.contextmanager
    def exact(self, context, key, expected_kind=None):
        lease = uuid.uuid4().hex
        with self.transaction():
            row = self.db.execute(
                "SELECT value FROM bindings WHERE context=? AND key=? AND admitted=1",
                (context, key)).fetchone()
            if row:
                self.db.execute("INSERT INTO pins VALUES (?,?)", (lease, row[0]))
        try:
            yield None if row is None else self.get(row[0], expected_kind)
        finally:
            if row:
                self.db.execute("DELETE FROM pins WHERE lease=?", (lease,))

    def gc(self):
        # SQLite temp tables keep mark state out of a Python graph-sized set.
        with self.transaction():
            self.db.execute("CREATE TEMP TABLE live(id TEXT PRIMARY KEY) WITHOUT ROWID")
            self.db.execute("""WITH RECURSIVE reach(id) AS (
                SELECT value FROM bindings UNION SELECT value FROM pins
                UNION SELECT child FROM edges JOIN reach ON parent=reach.id)
                INSERT INTO live SELECT id FROM reach""")
            self.db.execute("DELETE FROM edges WHERE parent NOT IN (SELECT id FROM live)")
            removed = self.db.execute("DELETE FROM records WHERE id NOT IN (SELECT id FROM live)").rowcount
            self.db.execute("DROP TABLE live")
        return removed

    def close(self):
        self.db.close()


class MerkleMap:
    """Canonical persistent treap, priority derived from the exact key.

    This tests path-local structural sharing. Filesystem policy/glob are separate.
    SHA collisions do not silently alias: keys and canonical bytes remain checked.
    """
    def __init__(self, store):
        self.store = store

    def node(self, ref):
        return json.loads(self.store.get(ref, "map")) if ref else None

    def make(self, key, value, left, right):
        children = tuple(x for x in (left, right) if x)
        return self.store.put("map", canonical([key, value, left, right]), children)

    @staticmethod
    def priority(key):
        return hashlib.sha256(key.encode()).digest(), key

    def split(self, root, key):
        if not root:
            return None, None
        k, v, left, right = self.node(root)
        if k < key:
            a, b = self.split(right, key)
            return self.make(k, v, left, a), b
        a, b = self.split(left, key)
        return a, self.make(k, v, b, right)

    def merge(self, a, b):
        if not a or not b:
            return a or b
        ak, av, al, ar = self.node(a)
        bk, bv, bl, br = self.node(b)
        if self.priority(ak) < self.priority(bk):
            return self.make(ak, av, al, self.merge(ar, b))
        return self.make(bk, bv, self.merge(a, bl), br)

    def edit(self, root, key, value):
        if root is None:
            return None if value is None else self.make(key, value, None, None)
        k, v, left, right = self.node(root)
        if key == k:
            return self.merge(left, right) if value is None else self.make(k, value, left, right)
        if value is not None and self.priority(key) < self.priority(k):
            left, right = self.split(root, key)
            return self.make(key, value, left, right)
        if key < k:
            return self.make(k, v, self.edit(left, key, value), right)
        return self.make(k, v, left, self.edit(right, key, value))

    def lookup(self, root, key):
        while root:
            k, v, left, right = self.node(root)
            if k == key:
                return v
            root = left if key < k else right
        return None

    def items(self, root, after=""):
        stack = []
        while root or stack:
            while root:
                node = self.node(root)
                if node[0] <= after:
                    root = node[3]
                else:
                    stack.append(node)
                    root = node[2]
            if stack:
                k, v, _, root = stack.pop()
                yield k, v


class Budget:
    """Reservation contract inspired by SkyWalker's ByteBudget (Apache-2.0).

    Measures explicitly charged capacity only, not RSS/heap. Parent credit is
    retained until every borrowed allocation is released, even after parent close.
    """
    def __init__(self, limit, parent=None):
        if limit <= 0:
            raise ValueError("positive budget required")
        self.limit, self.used, self.peak, self.parent = limit, 0, 0, parent
        self.lock = parent.owner.lock if parent else threading.RLock()

    def acquire(self, n):
        with self.lock:
            if n <= 0 or n > self.limit:
                raise ValueError("indivisible working set outside budget")
            if self.parent and self.parent.closed_chain():
                raise RuntimeError("closed owner")
            if n > self.limit - self.used:
                return None
            self.used += n
            self.peak = max(self.peak, self.used)
            if self.parent:
                self.parent.borrowed += n
            return Lease(self, n)


class Lease:
    def __init__(self, owner, n):
        self.owner, self.n = owner, n
        self.closed = self.released = False
        self.capacity = self.borrowed = 0

    def closed_chain(self):
        return self.closed or bool(self.owner.parent and self.owner.parent.closed_chain())

    def sub(self, n):
        with self.owner.lock:
            if self.closed_chain() or n <= 0 or self.capacity + n > self.n:
                raise ValueError("invalid sub-budget")
            self.capacity += n
            return Budget(n, self)

    def release(self):
        if not self.closed or self.released or self.borrowed:
            return
        self.released = True
        self.owner.used -= self.n
        if self.owner.parent:
            self.owner.parent.borrowed -= self.n
            self.owner.parent.release()

    def close(self):
        with self.owner.lock:
            self.closed = True
            self.release()


def logical_path(path):
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") for p in parts) or any(c in path for c in "\\\x00:"):
        raise ValueError("invalid logical path")
    return parts


def private_materialize(root, path, data):
    """Cooperating fixture only. Does not claim adversarial same-user confinement."""
    parts = logical_path(path)
    root = Path(root)
    root.mkdir(exist_ok=True)
    current = root
    for part in parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise ValueError("symlink parent")
        current.mkdir(exist_ok=True)
    dest = current / parts[-1]
    if dest.is_symlink():
        raise ValueError("symlink destination")
    dest.write_bytes(data)
    return dest
