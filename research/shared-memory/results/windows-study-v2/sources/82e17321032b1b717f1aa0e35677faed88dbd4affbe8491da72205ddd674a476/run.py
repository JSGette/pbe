"""Finite joint-admission validation, immutable graph replay and paired timing."""
import argparse,json,shutil,sqlite3,sys,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"));sys.path.insert(0,str(ROOT/"research"))
from measure import Runner,sha
from check import source_snapshot,assert_exact
from accounting import run as accounting
from projection import run as projection
M=1024**2
def write(p,v):p.write_text(json.dumps(v,indent=2),encoding="utf-8",newline="\n")
def load(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def snapshot(out):
    result=source_snapshot(out)
    for path in (HERE/"run.py",HERE/"PROTOCOL.md",HERE/"CACHE-AMENDMENT.md",HERE/"prepare.py",ROOT/"research/allocations/build.py",ROOT/"research/accounting/run.py",ROOT/"research/projection/run.py"):
        digest=sha(path);dest=out/"sources"/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());result[path.relative_to(ROOT).as_posix()]=digest
    return result
def common(command,sqlite=2*M,total=None):
    command=list(command)
    if command[0] in ("consume-bounded","census") and "--common-memory-budget" not in command:
        records=int(command[command.index("--memory-budget")+1]);command += ["--common-memory-budget",records+sqlite if total is None else total,"--sqlite-memory-budget",sqlite]
    return command
def shared(value):
    a=value["shared_memory"] if "shared_memory" in value else value
    assert a["root_before_release"]["used"]<=a["root_before_release"]["limit"]
    assert a["root_after_release"]["used"]==a["records_after_close"]["used"]==a["sqlite_after_close"]==0
    assert 0<a["sqlite_peak"]<=a["sqlite_limit"]==a["active_hard_limit"] and a["restored_hard_limit"]==0
    return a
def failure(row):return shared(json.JSONDecoder().raw_decode(row["stderr"].split("shared_memory_cleanup=",1)[1])[0])
def exploratory(runner,command):
    try:return runner.call(command)
    except AssertionError as error:
        # Runner has already retained the complete unexpected-exit receipt.
        row=json.loads((runner.out/"commands.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        if row.get("kind")!="finish" or row.get("exit_code")!=1 or error.args!=((row["argv"],1,row["stderr"]),):raise
        row["value"]=None;return row
class Checked(Runner):
    def __init__(self,exe,out,joint,probe):super().__init__(exe,out);self.joint=joint;self.probe=probe
    def call(self,command,**kw):
        command=list(command)
        if self.joint and command[0] in ("consume-bounded","census"):
            if "--project-records" not in command:command.append("--project-records")
            command=common(command)
        row=super().call(command,**kw)
        if "--common-memory-budget" in command:
            if row["exit_code"]==0:shared(row["value"]);projection.metrics(row["value"],True,self.probe)
            elif "shared_memory_cleanup=" in row["stderr"]:failure(row)
        return row
def correctness(args,scratch,out):
    old=accounting.bounded
    if args.joint:accounting.bounded=lambda *a,**kw:common(old(*a,**kw)+["--project-records"])
    try:return accounting.correctness(args,scratch,out,Checked(args.exe,out,args.joint,args.probe))
    finally:accounting.bounded=old
def bounded(db,context,dest,records=8*M,sqlite=2*M,total=None,joint=True):
    argv=accounting.bounded(db,context,dest,limit=records)+["--project-records"]
    return common(argv,sqlite,total) if joint else argv
def census(db,records=8*M,sqlite=2*M,total=None):return common(["census","--db",db,"--memory-budget",records,"--cache-bytes",131072,"--project-records"],sqlite,total)
def fixtures(args,scratch,out,runner):
    prior=Path(args.prior_study);study=load(prior/"study.json");assert study["status"]=="pass"
    data={}
    for graph in study["graphs"]:
        n=graph["files"];row=graph["modes"]["projected"]["consume"];argv=row["argv"]
        original=Path(argv[argv.index("--db")+1]);context=argv[argv.index("--context")+1];db=scratch/f"graph-{n}.db"
        with sqlite3.connect(original) as src,sqlite3.connect(db) as dst:src.backup(dst)
        manifest=prior/f"manifest-{n}.json";oracle=prior/f"oracle-{n}.json"
        assert sha(manifest)==graph["manifest_sha256"] and sha(oracle)==graph["oracle_sha256"]
        shutil.copyfile(manifest,out/manifest.name);shutil.copyfile(oracle,out/oracle.name)
        runner.log({"kind":"immutable_fixture_backup","files":n,"source_db":str(original),"destination":str(db),"backup_sha256":sha(db),"prior_study_sha256":sha(prior/"study.json"),"manifest_sha256":sha(manifest),"oracle_sha256":sha(oracle)})
        data[n]=(db,context,load(oracle)["providers"]["bundle"],{k:v for k,v in load(manifest).items() if k.startswith("inputs/")})
    return data
def study(args,scratch,out,runner):
    assert args.probe
    data=fixtures(args,scratch,out,runner);graphs=[]
    for n,record,sql,total in ((1000,2*M,2*M,4*M),(5000,4*M,4*M,8*M),(10000,8*M,4*M,12*M)):
        db,context,provider,hashes=data[n];dest=scratch/f"out-{n}"
        row=runner.call(bounded(db,context,dest,record,sql,total));shared(row["value"]);projection.metrics(row["value"],True,True);assert_exact(row["value"])
        accounting.outputs(dest,provider,hashes)
        count=runner.call(census(db,record,sql,total));shared(count["value"]);projection.metrics(count["value"],True,True)
        graphs.append({"files":n,"consume":row,"census":count})
    db,context,provider,hashes=data[10000]
    tight=exploratory(runner,bounded(db,context,scratch/"tight-out",8*M,2*M,10*M))
    if tight["exit_code"]==0:shared(tight["value"]);accounting.outputs(scratch/"tight-out",provider,hashes)
    else:assert tight["exit_code"]==1 and "out of memory" in tight["stderr"].lower();failure(tight)
    errors=[]
    for name,argv in (("sqlite-open-oom",census(scratch/"oom-open.db",8*M,65536)),("sqlite-query-oom",bounded(db,context,scratch/"oom-query-out",8*M,262144)),("record-denied",bounded(db,context,scratch/"denied-out",1))):
        row=runner.call(argv,expect=1);failure(row)
        if name.startswith("sqlite"):
            assert "out of memory" in row["stderr"].lower()
            assert ("sqlite_cleanup=" in row["stderr"])==(name=="sqlite-query-oom")
        errors.append({"name":name,"receipt":row})
    small,small_context,small_provider,small_hashes=data[1000]
    invalid_out=scratch/"output-is-file";invalid_out.write_text("occupied")
    row=runner.call(bounded(small,small_context,invalid_out),expect=1);failure(row);errors.append({"name":"output-error","receipt":row})
    corrupt=scratch/"corrupt.db"
    with sqlite3.connect(small) as src,sqlite3.connect(corrupt) as dst:
        src.backup(dst);dst.execute("UPDATE records SET data=? WHERE id=(SELECT id FROM records WHERE kind='blob' LIMIT 1)",(b"corrupt",));dst.commit()
    row=runner.call(bounded(corrupt,small_context,scratch/"corrupt-out"),expect=1);failure(row);assert "record integrity mismatch" in row["stderr"];errors.append({"name":"corruption","receipt":row})
    invalid=[]
    for name,record,sql,total in (("overcommit",8*M,2*M,10*M-1),("overflow",2**64-1,65536,2**64-1),("zero-record",0,2*M,2*M),("tiny-sql",1,65535,65536),("huge-sql",1,2**64-1,2**64-1)):
        path=scratch/(name+".db");row=runner.call(census(path,record,sql,total),expect=1);assert not path.exists();invalid.append({"name":name,"receipt":row})
    for name,options,command in (("missing-sql",["--common-memory-budget",10*M],"census"),("missing-common",["--sqlite-memory-budget",2*M],"census"),("unsupported-command",["--common-memory-budget",10*M,"--sqlite-memory-budget",2*M],"counts")):
        path=scratch/(name+".db");row=runner.call([command,"--db",path,"--memory-budget",8*M,"--cache-bytes",131072,*options],expect=1);assert not path.exists();invalid.append({"name":name,"receipt":row})
    recovery=runner.call(["gc","--db",db]);assert runner.call(["counts","--db",db])["value"]["leases"]==0
    dest=scratch/"recovered-out";row=runner.call(bounded(db,context,dest,8*M,4*M));shared(row["value"]);accounting.outputs(dest,provider,hashes)
    return {"graphs":graphs,"tight_split":tight,"errors":errors,"invalid":invalid,"recovery":{"gc":recovery,"consume":row}}
def benchmark(args,scratch,out,runner):
    assert not args.probe
    data=fixtures(args,scratch,out,runner);db,context,provider,hashes=data[1000];pairs=[]
    for i in range(10):
        pair={"index":i,"order":["legacy","joint"] if i%2==0 else ["joint","legacy"]}
        for mode in pair["order"]:
            dest=scratch/f"{mode}-{i}";row=runner.call(bounded(db,context,dest,joint=mode=="joint"));assert_exact(row["value"]);projection.metrics(row["value"],True,False)
            if mode=="joint":shared(row["value"])
            accounting.outputs(dest,provider,hashes);pair[mode]=row
        pairs.append(pair)
    return {"pairs":pairs}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["check","study","benchmark"])
    for name in ("exe","bazel","scratch","output"):p.add_argument("--"+name,required=True)
    p.add_argument("--probe",action="store_true");p.add_argument("--joint",action="store_true");p.add_argument("--correctness");p.add_argument("--prior-study");args=p.parse_args();args.exe=str(Path(args.exe).resolve());args.bazel=str(Path(args.bazel).resolve())
    scratch=Path(args.scratch).resolve();out=Path(args.output).resolve();scratch.mkdir(parents=True,exist_ok=False);out.mkdir(parents=True,exist_ok=False)
    metadata={"binary_sha256":sha(args.exe),"oracle_sha256":sha(args.bazel),"source_sha256":snapshot(out),"probe":args.probe,"joint":args.joint};write(out/"inputs.json",metadata)
    try:
        if args.correctness:
            correct=load(args.correctness);assert correct["status"]=="pass" and correct["binary_sha256"]==metadata["binary_sha256"] and correct["probe"]==args.probe and correct["joint"]
            for name,digest in correct["source_sha256"].items():assert sha(ROOT/name.replace("\\","/"))==digest,name
            metadata["correctness_sha256"]=sha(args.correctness)
        result=correctness(args,scratch,out) if args.phase=="check" else (study if args.phase=="study" else benchmark)(args,scratch,out,Runner(args.exe,out))
        result.update(metadata);result["status"]="pass";write(out/({"check":"check.json","study":"study.json","benchmark":"benchmark.json"}[args.phase]),result)
        print(json.dumps({"status":"pass","phase":args.phase,"joint":args.joint,"probe":args.probe}),flush=True)
    except Exception:
        (out/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8");raise
