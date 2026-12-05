import json
from pathlib import Path
import random
import sqlite3
import tempfile
import unittest
from primitives import Store, MerkleMap, Budget, Corrupt, Conflict, private_materialize


class PrimitivesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name)/"s.db")
    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()
    def test_map_canonical_random_edits(self):
        m = MerkleMap(self.store); root = None; expected = {}
        rng = random.Random(20261205)
        with self.store.transaction():
            for i in range(1000):
                k = str(rng.randrange(200)); v = str(i) if rng.random()>.3 else None
                root = m.edit(root,k,v)
                if v is None: expected.pop(k,None)
                else: expected[k]=v
                self.assertEqual(list(m.items(root)),sorted(expected.items()))
            reverse = None
            for k,v in reversed(sorted(expected.items())): reverse=m.edit(reverse,k,v)
            self.assertEqual(root,reverse)
            self.assertEqual(list(m.items(root,after="50")),[(k,v) for k,v in sorted(expected.items()) if k>"50"])
    def test_atomic_record_edges_on_failure(self):
        child=self.store.put("blob",b"child")
        self.store.db.execute("CREATE TRIGGER fail_edge BEFORE INSERT ON edges BEGIN SELECT RAISE(ABORT,'fault'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.store.put("node",b"parent",[child])
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM records").fetchone()[0],1)
    def test_integrity_conflict_and_revoke(self):
        a=self.store.put("blob",b"a"); b=self.store.put("blob",b"b")
        self.store.bind("ctx","key",a)
        with self.assertRaises(Conflict): self.store.bind("ctx","key",b)
        with self.store.exact("other","key") as value: self.assertIsNone(value)
        with self.store.exact("ctx","key","blob") as value: self.assertEqual(value,b"a")
        self.store.db.execute("UPDATE bindings SET admitted=0")
        with self.store.exact("ctx","key") as value: self.assertIsNone(value)
        self.store.db.execute("UPDATE bindings SET admitted=1")
        self.store.db.execute("UPDATE records SET data=? WHERE id=?",(b"bad",a))
        with self.assertRaises(Corrupt):
            with self.store.exact("ctx","key"): pass
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM pins").fetchone()[0],0)
    def test_root_lease_survives_gc(self):
        child=self.store.put("blob",b"child"); root=self.store.put("node",b"root",[child])
        dead=self.store.put("blob",b"dead"); self.store.bind("ctx","key",root)
        with self.store.exact("ctx","key"):
            self.store.db.execute("DELETE FROM bindings")
            self.assertEqual(self.store.gc(),1)
            self.assertEqual(self.store.get(child),b"child")
        self.assertEqual(self.store.gc(),2)
    def test_nested_budget_keeps_parent_credit(self):
        b=Budget(100); owner=b.acquire(80); sub=owner.sub(60); leaf=sub.acquire(50)
        owner.close(); self.assertEqual(b.used,80); self.assertIsNone(b.acquire(21))
        with self.assertRaises(RuntimeError): sub.acquire(1)
        leaf.close(); leaf.close(); self.assertEqual(b.used,0)
    def test_private_views_and_bad_paths(self):
        root=Path(self.tmp.name)
        a=private_materialize(root/"a","p/q",b"same")
        b=private_materialize(root/"b","p/q",b"same")
        a.write_bytes(b"changed"); self.assertEqual(b.read_bytes(),b"same")
        for p in ("../x","a/../b","/x","a//b","C:/x","a\\b","a/./b",""):
            with self.assertRaises(ValueError): private_materialize(root/"c",p,b"")

if __name__ == "__main__": unittest.main(verbosity=2)
