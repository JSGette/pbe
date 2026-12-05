"""Same bounded consumer and workload, alternating compiler profiles."""
import argparse
import json
from pathlib import Path
import traceback

from run import ROOT, HERE, Runner, workload, run_oracle, bounded, assert_budget, outputs, quarantine, snapshot, sha


def run(args):
    scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    checks={mode:json.loads(Path(getattr(args,mode+"_check")).read_text(encoding="utf-8")) for mode in ("release","perf")}
    runners={mode:Runner(getattr(args,mode),output/mode) for mode in ("release","perf")}
    implementations={}
    for mode in runners:
        assert checks[mode]["status"]=="pass" and checks[mode]["binary_sha256"]==sha(getattr(args,mode))
        implementations[mode]={k.replace("\\","/"):v for k,v in checks[mode]["source_sha256"].items() if k.endswith(".rs")}
    assert implementations["release"]==implementations["perf"]
    sources=snapshot(output)
    for path in (Path(__file__),HERE/"OPTIMIZATION-PROTOCOL.md"):
        digest=sha(path);dest=output/"sources"/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());sources[str(path.relative_to(ROOT)).replace("\\","/")]=digest
    workspace=scratch/"workspace";manifest=workload(workspace)
    oracle=run_oracle(workspace,args.bazel,scratch/"bazel-root",["bundle"])
    (output/"oracle.json").write_text(json.dumps(oracle,indent=2),encoding="utf-8");assert oracle["exit_code"]==0
    (output/"input-manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    db=scratch/"store.db";sealed=runners["perf"].call(["produce","--db",db,"--workspace",workspace,"--targets","bundle"])["value"]
    context=sealed["context"];quarantine(workspace,scratch,runners["perf"].log)
    hashes={k:v for k,v in manifest.items() if k.startswith("inputs/")};pairs=[]
    for index in range(10):
        pair={"index":index,"order":["release","perf"] if index%2==0 else ["perf","release"]}
        for mode in pair["order"]:
            destination=scratch/f"{mode}-{index}"
            row=runners[mode].call(bounded(db,context,destination));assert_budget(row["value"])
            outputs(destination,oracle["providers"]["bundle"],hashes);pair[mode]=row
        pairs.append(pair)
    result={"status":"pass","pairs":pairs,"implementation_sha256":implementations["perf"],"source_sha256":sources,
            "binary_sha256":{m:sha(getattr(args,m)) for m in runners},"correctness_sha256":{m:sha(getattr(args,m+"_check")) for m in runners},
            "binary_bytes":{m:Path(getattr(args,m)).stat().st_size for m in runners},"oracle_sha256":sha(args.bazel),"input_manifest_sha256":sha(output/"input-manifest.json")}
    (output/"comparison.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({"status":"pass","compiler_pairs":len(pairs),"output":str(output)}))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("release","perf","release-check","perf-check","bazel","scratch","output"):p.add_argument("--"+name,required=True)
    args=p.parse_args()
    try:run(args)
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True);(Path(args.output)/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8");raise
