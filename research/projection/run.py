"""Finite projected/full validation and separately scheduled paired measurements."""
import argparse,json,sqlite3,sys,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"));sys.path.insert(0,str(ROOT/"research"))
from measure import Runner,quarantine,sha
from check import source_snapshot,assert_exact
from oracle import run_oracle
from accounting import run as accounting
from allocations import run as allocations
LIMIT=8*1024**2

def write(path,value):path.write_text(json.dumps(value,indent=2),encoding="utf-8",newline="\n")
def snapshot(output):
    result=source_snapshot(output)
    for path in (HERE/"run.py",HERE/"PROTOCOL.md",HERE/"prepare.py",ROOT/"research/allocations/build.py",ROOT/"research/allocations/run.py",ROOT/"research/accounting/run.py"):
        digest=sha(path);dest=output/"sources"/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());result[path.relative_to(ROOT).as_posix()]=digest
    return result
def sqlite(value):
    s=value["sqlite_memory"];before=s["before_close"];after=s["after_close"]
    assert 0<before["current_bytes"]<=before["peak_bytes"]
    assert 0<=after["current_bytes"]<=before["current_bytes"] and after["peak_bytes"]>=before["peak_bytes"]
    assert before["connection_cache_bytes"]>0 and before["connection_schema_bytes"]>0
    return s
def metrics(value,project,probe):
    sqlite(value)
    a=value if value["command"]=="census" else value["result"]["accounting"]
    assert a["project_records"]==project and a["allocation_probe_enabled"]==probe
    assert a["after_drop"]["used"]==0 and a["budget"]["peak"]<=a["budget"]["limit"]
    if probe:allocations.observed(a)
    return a
def failed(row,probe):
    s,_=json.JSONDecoder().raw_decode(row["stderr"].split("sqlite_cleanup=",1)[1]);sqlite({"sqlite_memory":s})
    prefix="accounted_consumer_cleanup=" if "accounted_consumer_cleanup=" in row["stderr"] else "accounted_census_cleanup="
    a,_=json.JSONDecoder().raw_decode(row["stderr"].split(prefix,1)[1])
    assert a["after_drop"]["used"]==0
    if probe:allocations.observed(a)
    return a
def bounded(db,context,dest,project,limit=LIMIT):
    return accounting.bounded(db,context,dest,limit=limit)+(["--project-records"] if project else [])
def census(db,project,limit=LIMIT):
    return ["census","--db",db,"--memory-budget",limit,"--cache-bytes",131072]+(["--project-records"] if project else [])

class CheckedRunner(Runner):
    def __init__(self,exe,out,project,probe):super().__init__(exe,out);self.project=project;self.probe=probe
    def call(self,command,**kw):
        command=list(command)
        if self.project and command[0] in ("consume-bounded","census") and "--project-records" not in command:command.append("--project-records")
        row=super().call(command,**kw)
        if row["exit_code"]==0:
            sqlite(row["value"])
            if command[0] in ("consume-bounded","census"):metrics(row["value"],self.project,self.probe)
        return row

def checks(args,scratch,out):
    result={}
    original=accounting.bounded
    try:
        for project,mode in ((False,"full"),(True,"projected")):
            accounting.bounded=(lambda *a,**kw:original(*a,**kw)+["--project-records"]) if project else original
            child=scratch/mode;child.mkdir();dest=out/mode;dest.mkdir()
            runner=CheckedRunner(args.exe,dest,project,args.probe)
            result[mode]=accounting.correctness(args,child,dest,runner)
            assert result[mode]["status"]=="pass" and len(result[mode]["accounting_checks"])==14
            write(dest/"check.json",result[mode])
    finally:accounting.bounded=original
    return {"modes":result,"groups":70}

def shapes():
    enc=lambda v:json.dumps(v,ensure_ascii=True,separators=(",",":")).encode()
    base={"schema":"sealed-source/v1","module":"a"*64,"configuration":"b"*64,"sources":{"alpha":"b"*64}}
    for n in (0,1,3,4,5,7,8,9,63,64,65,4097,10000):
        yield f"ids-{n}","depset",enc({"order":"default","element_type":"Artifact","items":[f"{i:064x}" for i in range(n)]}),None,False,False
    for name,value in (("wide",{f"src{i:05d}":"a"*64 for i in range(10000)}),("escaped",{"\n😀\\":"\t\""*10000}),("long-single-escape",{"x"*250000+"\n":"v"}),("duplicate-map",None)):
        data=enc({**base,"sources":value}) if value is not None else enc(base).replace(b'"alpha":',b'"alpha":"x","alpha":')
        yield "context-"+name,"context",data,None,False,False
    for field in base:
        missing=dict(base);missing.pop(field)
        yield "missing-"+field,"context",enc(missing),None,True,False
        good=enc(base);duplicate=b'{'+enc(field)+b':'+enc(base[field])+b','+good[1:]
        yield "duplicate-"+field,"context",duplicate,None,True,False
    for name,change in (("bad-source",{"sources":{"alpha":42}}),("bad-map",{"sources":[]}),("huge-header",{"module":"a"*100000}),("bad-schema",{"schema":"other"})):
        yield name,"context",enc({**base,**change}),None,True,False
    for i,item in enumerate(("","a","G"*64,"a"*65)):
        yield f"bad-id-{i}","depset",enc({"order":"default","element_type":"Artifact","items":[item]}),None,True,False
    yield "escaped-valid-id","depset",b'{"order":"default","element_type":"Artifact","items":["'+b'\\u0061'*64+b'"]}',None,False,False
    yield "truncated-context","context",enc(base)[:-2],None,True,False
    yield "discarded-source-corruption","context",enc(base),None,True,True
    yield "refs-delimiter","context",enc(base),b'["'+b'a'*64+b'",',True,False
    yield "refs-escape","context",enc(base),b'["'+b'\\u0061'*64+b'"]',True,False
    yield "unknown-escaped-field","context",enc({**base,"x"*100000+"\n":None}),None,False,False

def study(args,scratch,out,runner):
    assert args.probe,"study uses allocator-observed binary"
    graphs=[]
    for files in (1000,5000,10000):
        work=scratch/f"workspace-{files}";manifest=allocations.workload(work,files//100)
        write(out/f"manifest-{files}.json",manifest)
        oracle=run_oracle(work,args.bazel,scratch/f"bazel-{files}",["bundle"]);write(out/f"oracle-{files}.json",oracle);assert oracle["exit_code"]==0
        runner.log({"kind":"bazel_oracle","argv":oracle["argv"],"exit_code":0,"receipt":f"oracle-{files}.json"})
        db=scratch/f"graph-{files}.db";sealed=runner.call(["produce","--db",db,"--workspace",work,"--targets","bundle"])["value"];sqlite(sealed)
        quarantine(work,scratch,runner.log);context=sealed["context"];hashes={k:v for k,v in manifest.items() if k.startswith("inputs/")}
        rejection=None
        if files>1000:
            rejection=runner.call(bounded(db,context,scratch/f"denied-{files}",False),expect=1);a=failed(rejection,True)
            assert "request exceeds byte-domain limit" in rejection["stderr"] and a["payload_reads"]==2
            assert runner.call(["counts","--db",db])["value"]["leases"]==0
        modes={}
        for project,mode,limit in ((False,"full",64*1024**2),(True,"projected",LIMIT)):
            dest=scratch/f"{mode}-{files}";row=runner.call(bounded(db,context,dest,project,limit));value=row["value"]
            assert_exact(value);a=metrics(value,project,True);assert value["result"]["materialized_files"]==files*2
            accounting.outputs(dest,oracle["providers"]["bundle"],hashes)
            c=runner.call(census(db,project,limit));metrics(c["value"],project,True)
            assert c["value"]["families"]["context"]["projected_source_entries"]==(files if project else 0)
            modes[mode]={"consume":row,"census":c}
        counts=runner.call(["counts","--db",db])["value"];assert counts["leases"]==0
        graphs.append({"files":files,"modes":modes,"rejection":rejection,"counts":counts,"manifest_sha256":sha(out/f"manifest-{files}.json"),"oracle_sha256":sha(out/f"oracle-{files}.json")})
    cases=[]
    for name,kind,original,refs,expect_error,tamper in shapes():
        db=scratch/(name+".db");runner.call(["counts","--db",db])
        data=original.replace(b"alpha",b"omega",1) if tamper else original
        encoded_refs=b"[]" if refs is None else refs
        ident=allocations.identity(kind,original,[])
        with sqlite3.connect(db) as conn:conn.execute("INSERT INTO records VALUES (?,?,?,?)",(ident,kind,data,encoded_refs))
        import hashlib
        fixture={"name":name,"kind":kind,"data_sha256":hashlib.sha256(data).hexdigest(),"refs_sha256":hashlib.sha256(encoded_refs).hexdigest(),"id":ident,"expected_error":expect_error}
        runner.log({"kind":"decoder_fixture_inserted",**fixture})
        row=runner.call(census(db,True),expect=int(expect_error));a=failed(row,True) if expect_error else metrics(row["value"],True,True)
        assert a["families"][kind]["allocation_probe"]["failed_decodes"]==int(expect_error)
        cases.append({**fixture,"metrics":a,"receipt_id":row["id"]})
    return {"graphs":graphs,"cases":cases}

def benchmark(args,scratch,out,runner):
    assert not args.probe,"performance must use normal O3 binary"
    work=scratch/"workspace";manifest=allocations.workload(work,10);write(out/"manifest.json",manifest)
    oracle=run_oracle(work,args.bazel,scratch/"bazel",["bundle"]);write(out/"oracle.json",oracle);assert oracle["exit_code"]==0
    db=scratch/"store.db";sealed=runner.call(["produce","--db",db,"--workspace",work,"--targets","bundle"])["value"]
    context=sealed["context"];quarantine(work,scratch,runner.log);hashes={k:v for k,v in manifest.items() if k.startswith("inputs/")}
    pairs=[]
    for index in range(10):
        pair={"index":index,"order":["full","projected"] if index%2==0 else ["projected","full"]}
        for mode in pair["order"]:
            dest=scratch/f"{mode}-{index}";row=runner.call(bounded(db,context,dest,mode=="projected"))
            assert_exact(row["value"]);metrics(row["value"],mode=="projected",False)
            accounting.outputs(dest,oracle["providers"]["bundle"],hashes);pair[mode]=row
        pairs.append(pair)
    return {"pairs":pairs,"input_manifest_sha256":sha(out/"manifest.json"),"scope":"same normal O3 binary, same output protocol and 8MiB/128KiB limits; full fresh process with ACK; OS caches warm/unspecified"}

def main(args):
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
    metadata={"binary_sha256":sha(args.exe),"oracle_sha256":sha(args.bazel),"source_sha256":snapshot(out),"probe":args.probe}
    if args.phase!="check":
        correct=json.loads(Path(args.correctness).read_text());assert correct["status"]=="pass" and correct["binary_sha256"]==metadata["binary_sha256"] and correct["probe"]==args.probe
        for name,digest in correct["source_sha256"].items():assert sha(ROOT/name.replace("\\","/"))==digest,name
        metadata["correctness_sha256"]=sha(args.correctness)
    write(out/"inputs.json",metadata)
    result=checks(args,scratch,out) if args.phase=="check" else (study if args.phase=="study" else benchmark)(args,scratch,out,Runner(args.exe,out))
    result.update(metadata);result["status"]="pass";write(out/(args.phase+".json"),result)
    print(json.dumps({"status":"pass","phase":args.phase,"groups":result.get("groups"),"cases":len(result.get("cases",[])),"graphs":[x["files"] for x in result.get("graphs",[])]}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["check","study","benchmark"])
    for name in ("exe","bazel","scratch","output"):p.add_argument("--"+name,required=True)
    p.add_argument("--probe",action="store_true");p.add_argument("--correctness");args=p.parse_args()
    try:main(args)
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True);(Path(args.output)/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8");raise
