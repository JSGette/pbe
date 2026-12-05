"""Pre-registered additional scale, fault and independent-seed checks."""
import argparse
import builtins
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import random
import sqlite3
import subprocess
import sys
import time

from experiments import Store, Budget, canonical, digest, _evaluate, _reuse, exact_child, timed, ROOT


def crash_child(path,stage,marker):
    s=Store(path);child=s.put("leaf",b"child")
    s.db.execute("BEGIN IMMEDIATE")
    data=b"root";root=digest("root",data)
    s.db.execute("INSERT INTO records VALUES (?,?,?)",(root,"root",data))
    if stage!="record":s.db.execute("INSERT INTO edges VALUES (?,0,?)",(root,child))
    if stage in ("binding","committed"):s.bind("ctx","key",root)
    if stage=="committed":s.db.execute("COMMIT")
    Path(marker).write_text("ready")
    while True:time.sleep(1)


def faults(scratch):
    rows=[]
    for stage in ("record","edge","binding","committed"):
        path=scratch/(stage+".db");marker=scratch/(stage+".ready")
        command=[sys.executable,str(Path(__file__)),"--crash-child",str(path),"--stage",stage,"--marker",str(marker)]
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        deadline=time.monotonic()+10
        while not marker.exists() and process.poll() is None and time.monotonic()<deadline:time.sleep(.01)
        if not marker.exists():
            process.kill();out,err=process.communicate();raise RuntimeError(str((out,err)))
        process.kill();process.wait(timeout=5)
        s=Store(path);root=digest("root",b"root")
        records=s.db.execute("SELECT count(*) FROM records WHERE id=?",(root,)).fetchone()[0]
        edges=s.db.execute("SELECT count(*) FROM edges WHERE parent=?",(root,)).fetchone()[0]
        bindings=s.db.execute("SELECT count(*) FROM bindings").fetchone()[0]
        expected=int(stage=="committed");assert (records,edges,bindings)==(expected,)*3
        integrity=s.db.execute("PRAGMA integrity_check").fetchone()[0];assert integrity=="ok";s.close()
        rows.append({"stage":stage,"argv":command,"exit_code":process.returncode,
            "root_records":records,"edges":edges,"bindings":bindings,"integrity":integrity})
    return {"kill_points":rows,"scope":"process kill, not physical power loss or disk-full injection"}


def independent_seeds():
    hits=misses=0
    for seed in range(10000):
        rng=random.Random(seed);state={"selector":"a","env":"e","a":"A","b":"B"};candidate=_evaluate(state)
        for i in range(10):
            key=rng.choice(["selector","env","a","b","absent","glob/a","glob/b","irrelevant"])
            if key=="selector":state[key]=rng.choice(["a","b"])
            elif rng.random()<.3:state.pop(key,None)
            else:state[key]=str(rng.randrange(20))
            candidate,hit=_reuse(state,candidate);assert candidate==_evaluate(state)
            hits+=hit;misses+=not hit
        budget=Budget(100);owner=budget.acquire(80);sub=owner.sub(60)
        leaves=[sub.acquire(10) for _ in range(6)];close=[owner]+leaves;rng.shuffle(close)
        for lease in close:
            lease.close();assert 0<=budget.used<=100
            if owner.closed and any(not leaf.closed for leaf in leaves):assert budget.used==80
        assert budget.used==0
    return {"independent_seeds":10000,"mutations_per_seed":10,"checks":100000,"reuse_hits":hits,
        "reuse_misses":misses,"lease_release_order_schedules":10000}


def exact_scale(scratch):
    path=scratch/"million.db";s=Store(path);n=1000000;child=None
    start=time.perf_counter_ns()
    for base in range(0,n,1000):
        with s.transaction():
            for i in range(base,base+1000):
                data=str(i).encode();ident=digest("dep",data)
                s.db.execute("INSERT INTO records VALUES (?,?,?)",(ident,"dep",data))
                if child:s.db.execute("INSERT INTO edges VALUES (?,0,?)",(ident,child))
                child=ident
        if base%100000==0:print("sealed dependencies",base,flush=True)
    with s.transaction():
        root=s.put("root",b"root",[child]);s.bind("sealed","root",root)
    for base in range(0,n,1000):
        with s.transaction():
            s.db.executemany("INSERT INTO records VALUES (?,?,?)",((digest("unrelated",str(i).encode()),"unrelated",str(i).encode()) for i in range(base,base+1000)))
    build=time.perf_counter_ns()-start;s.close();samples=[]
    for _ in range(5):
        start=time.perf_counter_ns()
        command=[sys.executable,str(Path(__file__)),"--strict-exact-child",str(path)]
        cp=subprocess.run(command,capture_output=True,text=True,check=True)
        samples.append({"argv":command,"fresh_process_ns":time.perf_counter_ns()-start,**json.loads(cp.stdout)})
    # One real root lease plus disk GC traversal over a million live dependencies.
    s=Store(path);start=time.perf_counter_ns()
    with s.exact("sealed","root"):
        s.db.execute("DELETE FROM bindings");removed=s.gc();assert removed==n
        assert s.get(child,"dep")==str(n-1).encode()
    gc_ns=time.perf_counter_ns()-start;s.close()
    return {"dependencies":n,"unrelated_records":n,"build_ns":build,"samples":samples,
        "gc_with_lease_ns":gc_ns,"unrelated_collected":removed,"scope":"1M+1M, not RFC 1M+100M; OS cache uncontrolled"}


def strict_exact_child(path):
    # exact_child opens the store first. The additional Python IO hooks are active
    # before its SQL lookup; native SQLite pager IO is intentionally permitted.
    originals=(io.open,os.open,os.stat,os.lstat)
    attempts=[]
    def denied(*a,**kw):attempts.append(repr(a));raise AssertionError("source metadata/IO attempted")
    # Store initialization uses Path conversion + sqlite native IO, no Python IO.
    io.open=os.open=os.stat=os.lstat=denied
    try:result=exact_child(path)
    finally:io.open,os.open,os.stat,os.lstat=originals
    result["extra_python_io_attempts"]=attempts
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--crash-child");parser.add_argument("--stage");parser.add_argument("--marker")
    parser.add_argument("--strict-exact-child");parser.add_argument("--scratch");parser.add_argument("--output")
    args=parser.parse_args()
    if args.crash_child:return crash_child(args.crash_child,args.stage,args.marker)
    if args.strict_exact_child:print(json.dumps(strict_exact_child(args.strict_exact_child)));return
    import psutil
    scratch=Path(args.scratch);scratch.mkdir(parents=True,exist_ok=False)
    result={"platform":platform.platform(),"source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "primitives_sha256":hashlib.sha256((ROOT/"research/poc/primitives.py").read_bytes()).hexdigest(),
        "qualification":"diagnostic_only","utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
    start=time.perf_counter_ns()
    for name,fn in (("crash",lambda:faults(scratch)),("independent_seeds",independent_seeds),("exact_scale",lambda:exact_scale(scratch))):
        print("starting",name,flush=True);timing,data=timed(fn);result[name]={"timing":timing,"data":data}
        with Path(args.output+".phases.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps({"phase":name,**result[name]})+"\n");f.flush();os.fsync(f.fileno())
    result["wall_ns"]=time.perf_counter_ns()-start
    if os.name=="nt":result["worker_os_peak_working_set_bytes"]=psutil.Process().memory_info().peak_wset
    else:
        import resource
        result["worker_os_peak_rss_bytes"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
    with Path(args.output).open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps({"status":"diagnostic_pass","wall_ns":result["wall_ns"]}))

if __name__=="__main__":main()
