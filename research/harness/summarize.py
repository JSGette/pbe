"""Descriptive summaries only; never turns a diagnostic pass into an M0 pass."""
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[2]
RESULTS=ROOT/"research/results"
def stats(values,scale=1):
    values=[v/scale for v in values]
    return {"median":statistics.median(values),"min":min(values),"max":max(values),"n":len(values)}


result={"qualification":"M0_INCOMPLETE","hosts":{}}
for host in ("windows","wsl"):
    cases={}
    for n in range(17):
        name=f"P{n:02}";folder="windows-v2" if host=="windows" and n in (9,16) else host+"-v1"
        path=RESULTS/folder/(name+".json");row=json.loads(path.read_text(encoding="utf-8"))
        cases[name]={"status":row["status"],"file":str(path.relative_to(ROOT)).replace("\\","/"),"worker_wall_ms":row["worker_wall_ns"]/1e6}
    def data(n):return json.loads((ROOT/cases[f"P{n:02}"]["file"]).read_text(encoding="utf-8"))["data"]
    summary={"cases":cases}
    p1=data(1);summary["map_reads"]={str(s["keys"]):stats(s["edit_record_reads"]) for s in p1["sizes"]}
    p3=data(3);summary["storage"]={engine:{"reads_per_s":stats([s[engine]["read_ops_s"] for s in p3["samples"]]),
        "sync_batches_per_s":stats([s[engine]["sync_batch_commits_s"] for s in p3["samples"]])} for engine in ("sqlite","rocks")}
    p4=data(4);summary["exact_100k"]={"lookup_ms":stats([s["lookup"]["wall_ns"] for s in p4["samples"]],1e6),
        "open_ms":stats([s["open_ns"] for s in p4["samples"]],1e6),"fresh_process_ms":stats([s["fresh_process_wall_ns"] for s in p4["samples"]],1e6)}
    p6=data(6);summary["reuse_model"]={k:v for k,v in p6.items() if k!="scope"};summary["reuse_model"]["edits"]=summary["reuse_model"].pop("seeds")
    summary["reuse_model"]["independent_seeds"]=1
    p7=data(7);summary["phase_timing"]={"barrier_ms":stats([r["a"]["wall_ns"] for r in p7["samples"]],1e6),
        "overlap_ms":stats([r["b"]["wall_ns"] for r in p7["samples"]],1e6),
        "paired_wall_reduction_pct":stats([100*(1-r["b"]["wall_ns"]/r["a"]["wall_ns"]) for r in p7["samples"]])}
    summary["layout"]=data(13)
    p14=data(14);summary["codec"]={"packed_bytes":p14["packed_bytes"],"json_bytes":p14["json_bytes"],
        "packed_ms":stats([r["packed_ns"] for r in p14["samples"]],1e6),"json_ms":stats([r["json_ns"] for r in p14["samples"]],1e6)}
    p15=data(15);summary["wire"]={"hand_ms":stats([r["a"]["wall_ns"] for r in p15["samples"]],1e6),
        "generated_ms":stats([r["b"]["wall_ns"] for r in p15["samples"]],1e6)}
    supplemental=RESULTS/(host+"-supplement.json")
    if supplemental.exists():
        extra=json.loads(supplemental.read_text(encoding="utf-8"));samples=extra["exact_scale"]["data"]["samples"]
        summary["exact_1m"]={"lookup_ms":stats([s["lookup"]["wall_ns"] for s in samples],1e6),"open_ms":stats([s["open_ns"] for s in samples],1e6),
            "gc_with_lease_seconds":extra["exact_scale"]["data"]["gc_with_lease_ns"]/1e9}
    result["hosts"][host]=summary
(RESULTS/"summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result,indent=2))
