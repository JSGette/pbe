"""Independent trace, subprocess, artifact and paired-statistic audit."""
import argparse,hashlib,json,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument("--require-current-source",action="store_true");args=p.parse_args()
checks=0
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def stats(v):return {"median":statistics.median(v),"min":min(v),"p95":max(v),"max":max(v)}
summary={"hosts":{},"qualification":"FINITE_FILEGROUP_DELIVERY_COMPARISON","m0":"incomplete"}
for host in ("windows","wsl"):
    folder=HERE/f"results/{host}-v1";prep=load(folder/"prepared.json");result=load(folder/"comparison.json")
    assert prep["status"]==result["status"]=="pass" and sha(folder/"prepared.json")==result["prepared_sha256"]
    for name,digest in prep["source_sha256"].items():
        name=name.replace("\\","/");assert sha(folder/"sources"/digest/Path(name).name)==digest
        if args.require_current_source:assert sha(ROOT/name)==digest,name
        checks+=1
    correct=ROOT/f"research/projection/results/{host}-normal-check-v1/check.json"
    assert sha(correct)==prep["correctness_sha256"] and load(correct)["binary_sha256"]==prep["binary_sha256"]["exe"]
    assert sha(folder/"input-manifest.json")==prep["manifest_sha256"] and sha(folder/"provider.json")==prep["provider_sha256"]
    starts={};ends={};requests={};server=None;shutdown=None
    for row in map(json.loads,(folder/"commands.jsonl").read_text().splitlines()):
        if row["kind"]=="start":assert row["id"] not in starts;starts[row["id"]]=row
        if row["kind"]=="finish":
            assert row["id"] in starts and row["id"] not in ends;ends[row["id"]]=row
            assert row["exit_code"]==starts[row["id"]]["expected_exit"]
            for stream in ("stdout","stderr"):assert sha(folder/row[stream])==row[stream+"_sha256"]
            checks+=1
        if row["kind"]=="request_finished":
            assert row["tag"] not in requests;requests[row["tag"]]=row
            assert sha(folder/row["trace"])==row["trace_sha256"]
            samples=list(map(json.loads,(folder/row["trace"]).read_text().splitlines()))
            assert len(samples)==row["sample_count"] and max(s["rss_sum"] for s in samples)==row["sampled_peak_rss_sum"]
            assert all(s["rss_sum"]==sum(m["rss"] for m in s["members"]) for s in samples)
            assert all(a["elapsed_ns"]<=b["elapsed_ns"] for a,b in zip(samples,samples[1:]))
            assert sum(s["wall_ns"] for s in row["stages"])<=row["wall_ns"]
            for stage in row["stages"]:assert all(ends[stage["id"]][k]==v for k,v in stage.items())
            for s in samples:
                for member in s["members"]:
                    assert row["processes"][str(member["pid"])]["created"]==member["created"]
            checks+=1
        if row["kind"]=="owned_server_discovered":server=row
        if row["kind"]=="owned_server_shutdown":shutdown=row
    assert starts.keys()==ends.keys() and server and shutdown and server["pid"]==shutdown["pid"] and not shutdown["still_alive"]
    assert "source digest mismatch" in (folder/prep["materializer_error"]["stages"][0]["stderr"]).read_text()
    for key in ("preflight_bazel","preflight_pbe","materializer_error"):
        saved=prep[key];assert all(requests[saved["tag"]][k]==v for k,v in saved.items())
    scenarios={}
    for scenario,pairs in result["cases"].items():
        assert scenario in ("cold","warm") and len(pairs)==10
        engines={}
        for i,pair in enumerate(pairs):
            assert pair["index"]==i and pair["order"]==(["pbe","bazel"] if i%2==0 else ["bazel","pbe"])
            for engine in ("pbe","bazel"):
                row=pair[engine];assert row["tag"]==f"{scenario}-{i}-{engine}"
                assert all(requests[row["tag"]][k]==v for k,v in row.items()) and row["sampled_peak_rss_sum"]>0
                if engine=="bazel":
                    assert any("java" in v["name"].lower() for v in row["processes"].values())
                    assert row["value"]["materialized_files"]==2000
                    if scenario=="warm":
                        assert row["server_rss_before"]>0 and row["server_rss_after"]>0
                        assert row["processes"][str(server["pid"])]["role"]=="resident-server"
                else:
                    value=row["value"];a=value["result"]["accounting"]
                    assert value["source_host_access_attempts"]==0 and value["result"]["materialized_files"]==2000
                    assert a["project_records"] and not a["allocation_probe_enabled"] and a["after_drop"]["used"]==0
                    assert a["budget"]["peak"]<=8388608 and value["sqlite_memory"]["after_close"]["current_bytes"]==0
                checks+=1
        for engine in ("pbe","bazel"):
            rows=[p[engine] for p in pairs]
            engines[engine]={key:stats([r[key] for r in rows]) for key in ("wall_ns","sampled_peak_rss_sum","observer_cpu_ns","server_rss_before","server_rss_after")}
            stage_count=len(rows[0]["stages"])
            assert all(len(r["stages"])==stage_count for r in rows)
            engines[engine]["stage_wall_ns"]=[stats([r["stages"][i]["wall_ns"] for r in rows]) for i in range(stage_count)]
        engines["paired_bazel_over_pbe_wall"]=stats([p["bazel"]["wall_ns"]/p["pbe"]["wall_ns"] for p in pairs])
        engines["paired_bazel_over_pbe_rss"]=stats([p["bazel"]["sampled_peak_rss_sum"]/p["pbe"]["sampled_peak_rss_sum"] for p in pairs])
        scenarios[scenario]=engines
    summary["hosts"][host]={"scenarios":scenarios,"binary_sha256":prep["binary_sha256"],"source_manifest_sha256":prep["manifest_sha256"],"provider_sha256":prep["provider_sha256"]}
summary["audit_checks"]=checks
(HERE/"results/summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8",newline="\n")
print(json.dumps({"status":"bazel_comparison_evidence_verified","checks":checks,"pairs":40,"timed_requests":80,"m0":"incomplete"}))
