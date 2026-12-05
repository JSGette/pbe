"""Audit separate observer-free requests, retaining the original memory campaign."""
import argparse,hashlib,json,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument("--require-current-source",action="store_true");args=p.parse_args()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def stats(v):return {"median":statistics.median(v),"min":min(v),"p95":max(v),"max":max(v)}
checks=0;summary={"hosts":{},"qualification":"FINITE_OBSERVER_FREE_FILEGROUP_DELIVERY","m0":"incomplete"}
for host in ("windows","wsl"):
    folder=HERE/f"results/{host}-wall-v1";inputs=load(folder/"inputs.json");result=load(folder/"comparison.json")
    assert result["status"]=="pass" and not result["memory_sampling"] and result["wait"]=="blocking-with-sleeping-deadline"
    assert result["inputs_sha256"]==sha(folder/"inputs.json")
    original=HERE/f"results/{host}-v1/prepared.json";assert inputs["prepared_sha256"]==sha(original)
    assert inputs["binary_sha256"]==load(original)["binary_sha256"]
    for name,digest in inputs["source_sha256"].items():
        name=name.replace("\\","/");assert sha(folder/"sources"/digest/Path(name).name)==digest
        if args.require_current_source:assert sha(ROOT/name)==digest,name
        checks+=1
    stages={};requests={};starts=[];server=None;shutdown=None
    for row in map(json.loads,(folder/"commands.jsonl").read_text().splitlines()):
        if row["kind"]=="request_start":starts.append(row["tag"])
        if row["kind"]=="stage_finished":
            assert row["id"] not in stages;stages[row["id"]]=row
            assert row["exit_code"]==row["expected_exit"]==0 and not row["timed_out"]
            for stream in ("stdout","stderr"):assert sha(folder/row[stream])==row[stream+"_sha256"]
            checks+=1
        if row["kind"]=="request_finished":
            assert row["tag"] not in requests;requests[row["tag"]]=row
            for stage in row["stages"]:assert all(stages[stage["id"]][k]==v for k,v in stage.items())
            assert sum(s["wall_ns"] for s in row["stages"])<=row["wall_ns"]
            checks+=1
        if row["kind"]=="owned_server_discovered":server=row
        if row["kind"]=="owned_server_shutdown":shutdown=row
    assert len(starts)==len(requests)==len(set(starts)) and set(starts)==requests.keys()
    assert server and shutdown and server["pid"]==shutdown["pid"] and not shutdown["still_alive"]
    scenarios={}
    for scenario,pairs in result["cases"].items():
        assert scenario in ("cold","warm") and len(pairs)==10;engines={}
        for i,pair in enumerate(pairs):
            assert pair["index"]==i and pair["order"]==(["pbe","bazel"] if i%2==0 else ["bazel","pbe"])
            for engine in ("pbe","bazel"):
                row=pair[engine];assert row["tag"]==f"{scenario}-{i}-{engine}"
                assert all(requests[row["tag"]][k]==v for k,v in row.items())
                if engine=="pbe":
                    v=row["value"];a=v["result"]["accounting"]
                    assert v["source_host_access_attempts"]==0 and v["result"]["materialized_files"]==2000
                    assert a["project_records"] and not a["allocation_probe_enabled"] and a["after_drop"]["used"]==0
                    assert v["sqlite_memory"]["after_close"]["current_bytes"]==0
                else:assert row["value"]["materialized_files"]==2000
                checks+=1
        for engine in ("pbe","bazel"):
            rows=[p[engine] for p in pairs];count=len(rows[0]["stages"])
            assert all(len(r["stages"])==count for r in rows)
            engines[engine]={"wall_ns":stats([r["wall_ns"] for r in rows]),"stage_wall_ns":[stats([r["stages"][i]["wall_ns"] for r in rows]) for i in range(count)]}
        engines["paired_bazel_over_pbe_wall"]=stats([p["bazel"]["wall_ns"]/p["pbe"]["wall_ns"] for p in pairs])
        scenarios[scenario]=engines
    summary["hosts"][host]={"scenarios":scenarios}
summary["audit_checks"]=checks
(HERE/"results/wall-summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8",newline="\n")
print(json.dumps({"status":"observer_free_evidence_verified","checks":checks,"pairs":40,"timed_requests":80,"m0":"incomplete"}))
