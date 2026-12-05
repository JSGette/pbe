"""Reproducible diagnostic mechanisms; see PROTOCOL.md for non-qualification limits."""
import asyncio
import builtins
import hashlib
import itertools
import json
import os
from pathlib import Path
import platform
import random
import sqlite3
import statistics
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"research/poc"))
from primitives import Store, MerkleMap, Budget, Corrupt, canonical, digest, private_materialize


def timed(fn):
    wall=time.perf_counter_ns(); cpu=time.process_time_ns()
    value=fn()
    return {"wall_ns":time.perf_counter_ns()-wall,"cpu_ns":time.process_time_ns()-cpu},value


def paired(a,b,n=5):
    rows=[]
    for i in range(n):
        row={"pair":i,"order":"ab" if i%2==0 else "ba"}
        for key,fn in (("a",a),("b",b)) if i%2==0 else (("b",b),("a",a)):
            row[key],_=timed(fn)
        rows.append(row)
    return rows


def p00(scratch, config):
    from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord
    calibration=[]
    for _ in range(5):
        outer=time.monotonic_ns(); measured,_=timed(lambda:time.sleep(.1))
        calibration.append({**measured,"independent_monotonic_ns":time.monotonic_ns()-outer})
    rows=[]
    for n in (1000,100000):
        def baseline():
            acc=0
            for i in range(n): acc+=i
            return acc
        def journal():
            with (scratch/"facts.bin").open("wb") as f:
                for i in range(n):
                    r=LogRecord(time_unix_nano=i+1,severity_number=9)
                    r.body.string_value="action.completed"
                    a=r.attributes.add(key="action.id"); a.value.int_value=i
                    data=r.SerializeToString(); f.write(len(data).to_bytes(4,"little")); f.write(data)
                f.flush(); os.fsync(f.fileno())
        rows.append({"events":n,"pairs":paired(baseline,journal),"journal_bytes":(scratch/"facts.bin").stat().st_size})
    return {"calibration":calibration,"event_cost":rows,
            "scope":"Python loop vs typed OTLP serialization and durable local file; not native SDK overhead"}


def p01(scratch, config):
    results=[]
    for n in (1000,10000):
        store=Store(scratch/f"map{n}.db"); m=MerkleMap(store); root=None
        reference={f"p/{i:08}":str(i) for i in range(n)}
        start=time.perf_counter_ns()
        with store.transaction():
            for k,v in reference.items(): root=m.edit(root,k,v)
        build_ns=time.perf_counter_ns()-start
        original=root; visits=[]; snapshots=[]
        for i in range(100):
            before=store.reads
            with store.transaction(): root=m.edit(root,f"p/{i:08}","edited")
            snapshots.append(root); visits.append(store.reads-before)
        assert m.lookup(original,"p/00000000")=="0"
        assert m.lookup(root,"p/00000000")=="edited"
        cursor=list(itertools.islice(m.items(root,after="p/00000095"),10))
        assert cursor[0][0]=="p/00000096"
        index=0
        def persistent():
            nonlocal index
            r=original
            with store.transaction():
                for j in range(100): r=m.edit(r,f"p/{j:08}",f"v{index}")
            index+=1
        def copy_dict():
            r=reference
            kept=[]
            for j in range(100):
                r=dict(r);r[f"p/{j:08}"]="edited";kept.append(r)
            return kept
        rows=paired(persistent,copy_dict)
        results.append({"keys":n,"build_ns":build_ns,"snapshot_roots":len(snapshots),
            "edit_record_reads":visits,"pairs":rows,"bytes":sum(p.stat().st_size for p in scratch.glob(f"map{n}.db*")),
            "comparison":"a=durable persistent edits; b=in-memory dict snapshot copies, unequal persistence"})
        store.close()
    return {"sizes":results}


def p02(scratch,config):
    a=private_materialize(scratch/"view-a","pkg/out",b"CAS")
    b=private_materialize(scratch/"view-b","pkg/out",b"CAS")
    a.write_bytes(b"changed");assert b.read_bytes()==b"CAS"
    paths={}
    for name in ("Case","case","caf\u00e9","cafe\u0301","x"*240):
        try:
            path=scratch/name;path.write_bytes(name.encode());paths[name]={"supported":True,"read":path.read_bytes().decode()}
        except OSError as e: paths[name]={"supported":False,"error":str(e)}
    case_distinct=(scratch/"Case").read_bytes()!=(scratch/"case").read_bytes()
    unicode_distinct=(scratch/"caf\u00e9").read_bytes()!=(scratch/"cafe\u0301").read_bytes()
    symlink={}
    try:
        target=scratch/"view-a/pkg";link=scratch/"link";link.symlink_to(target,target_is_directory=True)
        try: private_materialize(scratch,"link/escape",b"bad")
        except ValueError: symlink={"creation":True,"static_parent_rejected":True}
        else: raise AssertionError("symlink traversal accepted")
    except OSError as e: symlink={"creation":False,"error":str(e)}
    return {"private_copy_isolation":True,"case_distinct":case_distinct,"unicode_distinct":unicode_distinct,
            "paths":paths,"symlink":symlink,"strict_hostile_mode":"unsupported; no race-safe handles"}


def p03(scratch,config):
    from rocksdict import Rdict, Options, WriteBatch, WriteOptions, BlockBasedOptions, Cache
    n=10000;batch=100;value=b"v"*128;keys=[i.to_bytes(8,"big") for i in range(n)]
    order=list(range(n));random.Random(1).shuffle(order)
    rows=[]
    for pair in range(5):
        row={"pair":pair,"order":"sqlite-rocks" if pair%2==0 else "rocks-sqlite"}
        for kind in ("sqlite","rocks") if pair%2==0 else ("rocks","sqlite"):
            path=scratch/f"{kind}{pair}"
            if kind=="sqlite":
                db=sqlite3.connect(path,isolation_level=None)
                db.executescript("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;PRAGMA mmap_size=0;PRAGMA cache_size=-8192;CREATE TABLE kv(k BLOB PRIMARY KEY,v BLOB) WITHOUT ROWID;")
                def write():
                    for start in range(0,n,batch):
                        db.execute("BEGIN IMMEDIATE")
                        db.executemany("INSERT INTO kv VALUES (?,?)",((k,value) for k in keys[start:start+batch]))
                        db.execute("COMMIT")
                def read():
                    for i in order: assert db.execute("SELECT v FROM kv WHERE k=?",(keys[i],)).fetchone()[0]==value
            else:
                options=Options(raw_mode=True);options.create_if_missing(True)
                options.set_write_buffer_size(8*1024*1024);options.set_max_write_buffer_number(2)
                table=BlockBasedOptions();table.set_block_cache(Cache(8*1024*1024));options.set_block_based_table_factory(table)
                db=Rdict(str(path),options);wo=WriteOptions();wo.sync=True;wo.disable_wal=False
                def write():
                    for start in range(0,n,batch):
                        wb=WriteBatch(raw_mode=True)
                        for k in keys[start:start+batch]: wb.put(k,value)
                        db.write(wb,wo)
                def read():
                    for i in order: assert db[keys[i]]==value
            wr,_=timed(write);rd,_=timed(read);db.close()
            if kind=="sqlite":
                db=sqlite3.connect(path);assert db.execute("SELECT count(*) FROM kv").fetchone()[0]==n
            else:
                db=Rdict(str(path),options);assert db[keys[-1]]==value
            db.close()
            size=sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size
            row[kind]={"write":wr,"read":rd,"bytes_after_reopen":size,"logical_bytes":n*(128+8),
                "read_ops_s":n/(rd["wall_ns"]/1e9),"sync_batch_commits_s":(n/batch)/(wr["wall_ns"]/1e9)}
        rows.append(row)
    return {"records":n,"batch":batch,"samples":rows,
        "durability":"SQLite WAL FULL; RocksDB WAL enabled sync=true. No simulated power loss.",
        "cache":"SQLite 8MiB page cache; RocksDB 8MiB block + 2x8MiB write buffer; not equal total memory"}


def exact_child(path):
    before=time.perf_counter_ns();s=Store(path);opened=time.perf_counter_ns()-before
    access={"table_reads":{},"table_writes":{},"source_open_attempts":0}
    forbidden={"edges","dirty","child_refcounts"}
    def authorizer(action,a,b,c,d):
        if action==sqlite3.SQLITE_READ:
            access["table_reads"][a]=access["table_reads"].get(a,0)+1
            if a in forbidden:return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_INSERT,sqlite3.SQLITE_DELETE):
            access["table_writes"][a]=access["table_writes"].get(a,0)+1
            if a!="pins":return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    s.db.set_authorizer(authorizer)
    original=builtins.open
    def trap(*a,**kw):
        access["source_open_attempts"]+=1;raise AssertionError("source read attempted")
    builtins.open=trap
    try:
        t,value=timed(lambda:_lookup(s))
        assert value==b"root"
    finally: builtins.open=original
    s.close()
    return {"open_ns":opened,"lookup":t,"access":access,
        "scope":"SQL authorizer checks access classes; Python open trap, not native syscall tracing"}


def _lookup(s):
    with s.exact("sealed","root","root") as value:return value


def p04(scratch,config):
    path=scratch/"exact.db";s=Store(path);n=100000
    child=None
    start=time.perf_counter_ns()
    # Bulk sealed DAG insertion stays inside transactions; parent edges explicit.
    for base in range(0,n,1000):
        with s.transaction():
            for i in range(base,base+1000):
                data=str(i).encode();ident=digest("dep",data)
                s.db.execute("INSERT INTO records VALUES (?,?,?)",(ident,"dep",data))
                if child:s.db.execute("INSERT INTO edges VALUES (?,0,?)",(ident,child))
                child=ident
    with s.transaction():
        root=s.put("root",b"root",[child]);s.bind("sealed","root",root)
        s.db.executemany("INSERT INTO records VALUES (?,?,?)",((digest("unrelated",str(i).encode()),"unrelated",str(i).encode()) for i in range(n)))
    build=time.perf_counter_ns()-start;s.close()
    rows=[]
    for _ in range(5):
        start=time.perf_counter_ns()
        cp=subprocess.run([sys.executable,str(Path(__file__)),"exact-child",str(path)],capture_output=True,text=True,check=True)
        rows.append({"fresh_process_wall_ns":time.perf_counter_ns()-start,**json.loads(cp.stdout)})
    return {"dependency_chain":n,"unrelated_records":n,"build_ns":build,"samples":rows,"os_cache":"warm/uncontrolled"}


def p05(scratch,config):
    db=sqlite3.connect(scratch/"queue.db",isolation_level=None)
    db.executescript("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;PRAGMA cache_size=-8192;CREATE TABLE done(id INTEGER PRIMARY KEY,v INTEGER);CREATE TABLE waiters(id INTEGER PRIMARY KEY,producer INTEGER);CREATE TABLE frontier(id INTEGER PRIMARY KEY);")
    db.execute("INSERT INTO frontier VALUES (0)");n=100000;last=0;max_frontier=0
    def chain():
        nonlocal last,max_frontier
        for base in range(0,n,1000):
            db.execute("BEGIN IMMEDIATE")
            for _ in range(1000):
                (node,)=db.execute("SELECT id FROM frontier ORDER BY id LIMIT 1").fetchone()
                max_frontier=max(max_frontier,1)
                db.execute("DELETE FROM frontier WHERE id=?",(node,));last+=1
                db.execute("INSERT INTO done VALUES (?,?)",(node,last))
                if node+1<n:db.execute("INSERT INTO frontier VALUES (?)",(node+1,))
            db.execute("COMMIT")
    chain_t,_=timed(chain);assert last==n
    db.execute("BEGIN IMMEDIATE");db.executemany("INSERT INTO waiters VALUES (?,?)",((i,1) for i in range(10000)));db.execute("COMMIT")
    def fanin():
        total=0
        cur=db.execute("SELECT v FROM done LIMIT 10000")
        while chunk:=cur.fetchmany(128):total+=sum(v for (v,) in chunk)
        return total
    fan_t,total=timed(fanin);assert total==10000*10001//2
    waiter_count=db.execute("SELECT count(*) FROM waiters").fetchone()[0];db.close()
    b=Budget(4096);errors=[]
    def borrow():
        try:
            for _ in range(100):
                lease=b.acquire(128)
                if lease:lease.close()
        except Exception as e:errors.append(str(e))
    threads=[threading.Thread(target=borrow) for _ in range(64)]
    for t in threads:t.start()
    for t in threads:t.join()
    assert not errors and b.used==0 and b.peak<=b.limit
    return {"chain_nodes":n,"chain":chain_t,"frontier_peak_rows":max_frontier,"fanin":fan_t,
        "disk_waiters":waiter_count,"budget_peak":b.peak,"scope":"iterative disk-state model, not typed production evaluator"}


def _evaluate(state):
    branch=state["selector"];keys=["selector","env",branch]
    matches=sorted(k for k in state if k.startswith("glob/"));keys+=matches
    observed={k:state.get(k) for k in keys};observed["@glob"]=matches
    observed["absent"]=state.get("absent")
    value=digest("value",canonical(observed))
    return value,observed


def _reuse(state,candidate):
    value,observed=candidate
    for k,v in observed.items():
        actual=sorted(x for x in state if x.startswith("glob/")) if k=="@glob" else state.get(k)
        if actual!=v:return _evaluate(state),False
    return candidate,True


def p06(scratch,config):
    state={"selector":"a","env":"e","a":"A","b":"B"};candidate=_evaluate(state)
    rng=random.Random(20261205);hits=misses=0;reuse_ns=cold_ns=producer_ns=0
    for i in range(10000):
        key=rng.choice(["selector","env","a","b","absent","glob/a","glob/b","irrelevant"])
        start=time.perf_counter_ns();state=dict(state)
        if key=="selector":state[key]=rng.choice(["a","b"])
        elif rng.random()<.3:state.pop(key,None)
        else:state[key]=str(rng.randrange(20))
        producer_ns+=time.perf_counter_ns()-start
        t,(candidate,hit)=timed(lambda:_reuse(state,candidate));reuse_ns+=t["wall_ns"]
        t,oracle=timed(lambda:_evaluate(state));cold_ns+=t["wall_ns"]
        assert candidate==oracle,(i,state,candidate,oracle)
        hits+=hit;misses+=not hit
    return {"seeds":10000,"hits":hits,"misses":misses,"producer_ns":producer_ns,
        "consumer_revalidate_ns":reuse_ns,"consumer_cold_ns":cold_ns,
        "producer_plus_revalidate_ns":producer_ns+reuse_ns,"producer_plus_cold_ns":producer_ns+cold_ns,
        "scope":"finite selector/negative/glob model; not captured Starlark dependencies"}


def p07(scratch,config):
    marker=scratch/"done";events=[]
    script="import pathlib,sys,time; time.sleep(.1); pathlib.Path(sys.argv[1]).write_text('done')"
    def causal(early):
        finished=threading.Event();start=time.perf_counter_ns();timeline=[]
        def produce():
            child=subprocess.Popen([sys.executable,"-c",script,str(marker)])
            child.wait(timeout=5);assert child.returncode==0 and marker.read_text()=="done"
            timeline.append({"event":"action.completed","ns":time.perf_counter_ns()-start});finished.set()
        def discover():
            passed=finished.wait(.5)
            timeline.append({"event":"discovery.released" if passed else "discovery.timeout","ns":time.perf_counter_ns()-start})
            return passed
        if early:
            thread=threading.Thread(target=produce);thread.start();passed=discover();thread.join()
        else:
            passed=discover();produce()
        return passed,timeline
    passed,events=causal(True);negative,negative_events=causal(False)
    assert passed and not negative
    def action():subprocess.run([sys.executable,"-c",script,str(marker)],check=True)
    def barrier():time.sleep(.1);action()
    def overlap():
        t=threading.Thread(target=lambda:time.sleep(.1));t.start();action();t.join()
    return {"causal_events":events,"barrier_control_events":negative_events,"barrier_latch_control":"times out as expected", "samples":paired(barrier,overlap),
        "scope":"real subprocess, simulated discovery; controller CPU excludes child, end-to-end wall includes child"}


class Cohort:
    def __init__(self):self.entries={};self.physical=0;self.terminated=0
    async def producer(self,key,env):
        self.physical+=1
        p=await asyncio.create_subprocess_exec(sys.executable,"-c","import os,time;time.sleep(.15);print(os.environ['PBE_TEST_ENV'])",
            stdout=asyncio.subprocess.PIPE,env={**os.environ,"PBE_TEST_ENV":env})
        try:
            out,_=await p.communicate();assert p.returncode==0;return out.decode().strip()
        except asyncio.CancelledError:
            p.kill();await p.wait();self.terminated+=1;raise
    async def join(self,env):
        key=digest("exec",canonical({"program":sys.executable,"command":"sleep+print","env":env,"inputs":[],"schema":1}))
        if key not in self.entries:self.entries[key]=[asyncio.create_task(self.producer(key,env)),0]
        entry=self.entries[key];entry[1]+=1
        try:return await asyncio.shield(entry[0])
        finally:
            entry[1]-=1
            if entry[1]==0:
                if not entry[0].done():
                    entry[0].cancel()
                    try:await entry[0]
                    except asyncio.CancelledError:pass
                self.entries.pop(key,None)


def p08(scratch,config):
    async def probe():
        c=Cohort();tasks=[asyncio.create_task(c.join("same")) for _ in range(64)]
        await asyncio.sleep(.05);tasks[0].cancel()
        out=await asyncio.gather(*tasks,return_exceptions=True)
        assert isinstance(out[0],asyncio.CancelledError) and out[1:]==["same"]*63
        assert c.physical==1
        different=await asyncio.gather(c.join("one"),c.join("two"));assert different==["one","two"] and c.physical==3
        task=asyncio.create_task(c.join("last"));await asyncio.sleep(.05);start=time.perf_counter_ns();task.cancel()
        try:await task
        except asyncio.CancelledError:pass
        cleanup=time.perf_counter_ns()-start
        assert not c.entries and c.terminated==1 and cleanup<5e9
        return {"subscribers":64,"physical_for_shared":1,"total_physical":c.physical,"last_cancel_cleanup_ns":cleanup,
            "initiator_cancel_preserved_other_subscribers":True,"changed_environment_not_shared":True,
            "scope":"immediate subprocess lifetime only; descendant job/process-group containment absent"}
    return asyncio.run(probe())


if __name__=="__main__" and len(sys.argv)>1 and sys.argv[1]=="exact-child":
    print(json.dumps(exact_child(sys.argv[2])))
