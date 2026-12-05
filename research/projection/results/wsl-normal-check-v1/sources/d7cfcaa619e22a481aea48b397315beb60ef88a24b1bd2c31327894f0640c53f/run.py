"""Allocator-observed finite decoder shapes and larger real-oracle fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import traceback

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"))
from measure import Runner,quarantine,sha
from check import source_snapshot,assert_exact
from oracle import run_oracle
sys.path.insert(0,str(ROOT/"research"))
from accounting.run import bounded,outputs

LIMIT=64*1024**2

def snapshot(output):
    result=source_snapshot(output)
    for path in (HERE/"run.py",HERE/"build.py",HERE/"PROTOCOL.md",ROOT/"research/accounting/run.py"):
        digest=sha(path);dest=output/"sources"/digest/path.name
        dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes())
        result[path.relative_to(ROOT).as_posix()]=digest
    return result

def observed(a):
    assert a["allocation_probe_enabled"] and a["after_drop"]["used"]==0
    assert a["budget"]["peak"]<=a["budget"]["limit"]
    for family in a["families"].values():
        probe=family["allocation_probe"]
        assert probe["max_reservation_fraction"]<=1
        if probe["attempts"]:assert probe["allocation_calls"]>0 and probe["requested_bytes"]>0

def error_metrics(row,prefix):
    # Error context is one JSON object followed by the causal message.
    text=row["stderr"].split(prefix+"=",1)[1]
    a,_=json.JSONDecoder().raw_decode(text);observed(a);return a

def workload(path,groups):
    path.mkdir(parents=True);(path/"MODULE.bazel").write_bytes(b'module(name="pbe_native_slice")\n');(path/"inputs").mkdir()
    rules=[]
    for group in range(groups):
        names=[]
        for item in range(100):
            name=f"inputs/g{group:02d}-{item:03d}.txt";names.append(name)
            (path/name).write_bytes((f"pbe-native-slice/{group}/{item}\n".encode()*32)[:256])
        rules.append(f'filegroup(name="g{group}", srcs={json.dumps(names[:99])}, data={json.dumps(names[99:])})')
    rules.append('filegroup(name="bundle", srcs='+json.dumps([f":g{i}" for i in range(groups)])+')')
    (path/"BUILD.bazel").write_bytes(("\n".join(rules)+"\n").encode())
    return {p.relative_to(path).as_posix():sha(p) for p in sorted(path.rglob("*")) if p.is_file()}

def identity(kind,data,refs):
    h=hashlib.sha256();h.update(b"PBE/native-slice/record/v1\0")
    for item in (kind.encode(),data):h.update(len(item).to_bytes(8,"little"));h.update(item)
    h.update(len(refs).to_bytes(8,"little"))
    for ref in refs:h.update(ref.encode())
    return h.hexdigest()

def shapes():
    def encoded(value):return json.dumps(value,ensure_ascii=True,separators=(",",":")).encode()
    for n in (0,1,3,4,5,7,8,9,15,16,17,31,32,33,63,64,65,127,128,129,255,256,257,1023,1024,1025,4095,4096,4097,10000):
        yield f"empty-strings-{n}","dependencies",encoded([""]*n),[],False,None
    yield "escaped-unicode","dependencies",encoded(["\u263a\U0001f600\\\n"*128]*257),[],False,None
    yield "wide-context","context",encoded({"schema":"sealed-source/v1","module":"a"*64,"configuration":"b"*64,"sources":{f"src{i:05d}":"c"*64 for i in range(10000)}}),[],False,None
    yield "raw-16mib","blob",bytes(range(256))*65536,[],False,None
    yield "many-refs","blob",b"x",[f"{i:064x}" for i in range(10000)],False,None
    yield "partial-json-error","dependencies",b'["'+b'x'*50000+b'",',[],True,None
    yield "wrong-element-type","dependencies",encoded(["x"*50000,42]),[],True,None
    yield "invalid-refs","blob",b"x",[],True,b'["bad"]'
    yield "integrity-mismatch","blob",b"x",[],True,b'[]'

def run(args):
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
    runner=Runner(args.exe,output)
    metadata={"binary_sha256":sha(args.exe),"oracle_sha256":sha(args.bazel),"source_sha256":snapshot(output)}
    correct=json.loads(Path(args.correctness).read_text());assert correct["status"]=="pass" and correct["binary_sha256"]==metadata["binary_sha256"]
    for name,digest in correct["source_sha256"].items():assert sha(ROOT/name.replace("\\","/"))==digest,name
    metadata["correctness_sha256"]=sha(args.correctness)
    (output/"inputs.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    results=[]
    for files in (1000,5000):
        workspace=scratch/f"workspace-{files}";manifest=workload(workspace,files//100)
        (output/f"manifest-{files}.json").write_text(json.dumps(manifest,indent=2))
        oracle=run_oracle(workspace,args.bazel,scratch/f"bazel-{files}",["bundle"])
        (output/f"oracle-{files}.json").write_text(json.dumps(oracle,indent=2));assert oracle["exit_code"]==0,oracle["stderr"]
        runner.log({"kind":"bazel_oracle","argv":oracle["argv"],"exit_code":oracle["exit_code"],"receipt":f"oracle-{files}.json"})
        db=scratch/f"graph-{files}.db"
        sealed=runner.call(["produce","--db",db,"--workspace",workspace,"--targets","bundle"])["value"]
        quarantine(workspace,scratch,runner.log);context=sealed["context"]
        with sqlite3.connect(db) as conn:
            data_len,refs_len=conn.execute("SELECT length(data),length(refs) FROM records WHERE kind='context'").fetchone()
        context_reserve=64*data_len+4*refs_len+4096
        hashes={k:v for k,v in manifest.items() if k.startswith("inputs/")}
        small=runner.call(bounded(db,context,scratch/f"small-{files}"),expect=0 if files==1000 else 1)
        if files==1000:
            assert_exact(small["value"]);observed(small["value"]["result"]["accounting"])
            outputs(scratch/f"small-{files}",oracle["providers"]["bundle"],hashes)
        else:
            a=error_metrics(small,"accounted_consumer_cleanup")
            # A request larger than the entire domain is a permanent error;
            # `denied` counts only temporary exhaustion by other live handles.
            assert context_reserve>8388608 and a["budget"]["denied"]==0
            assert "request exceeds byte-domain limit" in small["stderr"]
            assert a["families"]["context"]["allocation_probe"]["attempts"]==0 and a["payload_reads"]==2
            assert runner.call(["counts","--db",db])["value"]["leases"]==0
        destination=scratch/f"large-{files}"
        consumed=runner.call(bounded(db,context,destination,limit=LIMIT))["value"]
        assert_exact(consumed);observed(consumed["result"]["accounting"]);outputs(destination,oracle["providers"]["bundle"],hashes)
        assert consumed["result"]["materialized_files"]==files*2
        census=runner.call(["census","--db",db,"--memory-budget",LIMIT,"--cache-bytes",131072])["value"]
        observed(census);assert len(census["families"])==11 and all(x["loads"] for x in census["families"].values())
        counts=runner.call(["counts","--db",db])["value"];assert counts["leases"]==0
        results.append({"files":files,"context_reservation_bytes":context_reserve,"small_budget":small,"consumed":consumed,"census":census,"counts":counts,
                        "manifest_sha256":sha(output/f"manifest-{files}.json"),"oracle_sha256":sha(output/f"oracle-{files}.json")})
    cases=[]
    for name,kind,data,refs,fail,refs_override in shapes():
        db=scratch/(name+".db");runner.call(["counts","--db",db])
        encoded_refs=json.dumps(refs,separators=(",",":")).encode() if refs_override is None else refs_override
        ident=identity(kind,b"y" if name=="integrity-mismatch" else data,refs)
        with sqlite3.connect(db) as conn:conn.execute("INSERT INTO records VALUES (?,?,?,?)",(ident,kind,data,encoded_refs))
        fixture={"name":name,"kind":kind,"data_bytes":len(data),"data_sha256":hashlib.sha256(data).hexdigest(),"refs_bytes":len(encoded_refs),"refs_sha256":hashlib.sha256(encoded_refs).hexdigest(),"id":ident,"expected_error":fail}
        runner.log({"kind":"synthetic_decoder_record_inserted",**fixture})
        row=runner.call(["census","--db",db,"--memory-budget",LIMIT,"--cache-bytes",131072],expect=1 if fail else 0)
        metrics=error_metrics(row,"accounted_census_cleanup") if fail else row["value"]
        observed(metrics);assert metrics["families"][kind]["allocation_probe"]["failed_decodes"]==int(fail)
        cases.append({**fixture,"metrics":metrics,"receipt_id":row["id"]})
    return {"status":"pass",**metadata,"graphs":results,"decoder_cases":cases,"scope":"diagnostic allocation traffic; no performance qualification or general heap bound"}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("exe","bazel","scratch","output","correctness"):p.add_argument("--"+name,required=True)
    args=p.parse_args()
    try:
        result=run(args);(Path(args.output)/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(json.dumps({"status":"pass","graphs":[x["files"] for x in result["graphs"]],"decoder_cases":len(result["decoder_cases"])}))
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True);(Path(args.output)/"failure.txt").write_text(traceback.format_exc());raise
