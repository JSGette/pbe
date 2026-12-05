"""Verify sources, raw outcomes, semantic/lifetime checks and allocation bounds."""
import json
from pathlib import Path
import re
import sys
import argparse

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"))
from measure import sha
sys.path.insert(0,str(HERE))
from run import shapes,identity,observed
import hashlib

checks=0
parser=argparse.ArgumentParser()
parser.add_argument("--require-current-source",action="store_true")
options=parser.parse_args()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def sources(folder,data,native_only=False):
    global checks
    for name,digest in data["source_sha256"].items():
        name=name.replace("\\","/")
        assert sha(folder/"sources"/digest/Path(name).name)==digest
        if options.require_current_source and (not native_only or name.startswith("research/native/") or name=="research/allocations/build.py"):
            assert sha(ROOT/name)==digest,name
        checks+=1

def commands(folder,probe):
    global checks
    starts={};ends={}
    for row in map(json.loads,(folder/"commands.jsonl").read_text().splitlines()):
        kind=row["kind"]
        if kind in ("start","parallel_start","hold_start"):
            assert row["id"] not in starts;starts[row["id"]]=row
        if kind in ("finish","parallel_finish","hold_finished"):
            assert row["id"] in starts and row["id"] not in ends;ends[row["id"]]=row
            if kind=="parallel_finish":
                assert sha(folder/row["stdout_path"])==row["stdout_sha256"]
                assert sha(folder/(row["id"]+".stderr.txt"))==row["stderr_sha256"]
            elif kind=="finish" and row["exit_code"]==0:
                value=json.loads(row["stdout"])
                if value["command"] in ("consume","consume-bounded","exact","warm"):
                    assert value["source_host_access_attempts"]==0
                    for sample in value["samples"]:
                        access=sample["lookup"]["sql_access"]
                        assert not access["denied"] and "edges" not in access["reads"] and set(access["writes"])<={"leases"}
                if value["command"] in ("consume-bounded","census"):
                    a=value if value["command"]=="census" else value["result"]["accounting"]
                    assert a["allocation_probe_enabled"]==probe and a["after_drop"]["used"]==0
                    if probe:observed(a)
            checks+=1
    assert starts.keys()==ends.keys()
    return ends

summary={"hosts":{},"m0":"incomplete","qualification":"FINITE_RUST_ALLOCATION_TRAFFIC_BOUND_PASS"}
for host in ("windows","wsl"):
    unit_folder=HERE/f"results/{host}-units-v1";units=load(unit_folder/"unit.json")
    assert units["status"]=="pass";sources(unit_folder,units,native_only=True)
    for mode,n in (("normal",7),("probe",11)):
        assert units["profiles"][mode]["exit_code"]==0
        assert f"test result: ok. {n} passed" in (unit_folder/(mode+".stdout.txt")).read_text()
        checks+=1
    observer_folder=HERE/f"results/{host}-observer-v3"
    observer_rows=list(map(json.loads,(observer_folder/"commands.jsonl").read_text().splitlines()))
    failure=next(x for x in observer_rows if x["kind"]=="finish")
    assert failure["exit_code"]==1 and failure["stderr"]=="E"*131072
    held=[x for x in observer_rows if x["kind"]=="parallel_finish"]
    assert len(held)==2
    for row in held:
        assert sha(observer_folder/row["stdout_path"])==row["stdout_sha256"]
        assert sha(observer_folder/(row["id"]+".stderr.txt"))==row["stderr_sha256"]
        raw=(observer_folder/row["stdout_path"]).read_bytes()
        if row["killed"]:assert raw==b'{"unfinished":'
        else:assert json.loads(raw)["padding"]=="X"*131072
        checks+=1
    for profile in ("normal","probe"):
        version="v4" if profile=="probe" else "v3"
        folder=HERE/f"results/{host}-{profile}-check-{version}";correct=load(folder/"check.json")
        assert correct["status"]=="pass" and correct["base_groups"]==21 and len(correct["accounting_checks"])==14
        sources(folder,correct);sources(folder/"base",load(folder/"base/inputs.json"))
        commands(folder,profile=="probe");commands(folder/"base",profile=="probe")
        c=correct["concurrency"]
        assert c["producers"]==4 and c["parallel_collectors"]==8
        assert c["recovered"]["reaped_leases"]==1 and c["recovered"]["removed_records"]==0
        assert all(c["final_counts"][k]==0 for k in ("records","edges","bindings","leases"))
        if profile=="probe":probe_check=correct
    folder=HERE/f"results/{host}-study-v2";result=load(folder/"result.json");sources(folder,result)
    assert result["status"]=="pass" and result["binary_sha256"]==probe_check["binary_sha256"]
    assert result["correctness_sha256"]==sha(HERE/f"results/{host}-probe-check-v4/check.json")
    receipts=commands(folder,True)
    raw_successes=[json.loads(r["stdout"]) for r in receipts.values() if r["kind"]=="finish" and r["exit_code"]==0]
    graphs=[]
    for graph in result["graphs"]:
        n=graph["files"];assert n in (1000,5000)
        assert graph["counts"]["leases"]==0
        for key in ("consumed","census","counts"):assert graph[key] in raw_successes,key
        assert sha(folder/f"manifest-{n}.json")==graph["manifest_sha256"]
        assert sha(folder/f"oracle-{n}.json")==graph["oracle_sha256"]
        oracle=load(folder/f"oracle-{n}.json");assert oracle["exit_code"]==0
        assert graph["consumed"]["result"]["materialized_files"]==2*n
        observed(graph["census"]);observed(graph["consumed"]["result"]["accounting"])
        assert sum(x["loads"] for x in graph["census"]["families"].values())==graph["census"]["unique_records"]
        small=graph["small_budget"];assert small["stdout"]==receipts[small["id"]]["stdout"]
        assert small["exit_code"]==(0 if n==1000 else 1)
        if n==5000:assert graph["context_reservation_bytes"]>8388608 and "request exceeds byte-domain limit" in small["stderr"]
        family=graph["census"]["families"]
        graphs.append({"files":n,"records":graph["census"]["unique_records"],"context_reservation_bytes":graph["context_reservation_bytes"],"consumption_budget_peak":graph["consumed"]["result"]["accounting"]["budget"]["peak"],
                       "max_census_traffic_fraction":max(f["allocation_probe"]["max_reservation_fraction"] for f in family.values()),"families":family})
        checks+=1
    assert [g["files"] for g in graphs]==[1000,5000]
    expected=list(shapes());assert len(result["decoder_cases"])==len(expected)==38
    for case,(name,kind,data,refs,fail,override) in zip(result["decoder_cases"],expected):
        assert case["name"]==name and case["kind"]==kind and case["expected_error"]==fail
        assert case["data_sha256"]==hashlib.sha256(data).hexdigest()
        encoded=json.dumps(refs,separators=(",",":")).encode() if override is None else override
        assert case["refs_sha256"]==hashlib.sha256(encoded).hexdigest()
        assert case["id"]==identity(kind,b"y" if name=="integrity-mismatch" else data,refs)
        observed(case["metrics"])
        assert case["metrics"]["families"][kind]["allocation_probe"]["failed_decodes"]==int(fail)
        assert receipts[case["receipt_id"]]["exit_code"]==int(fail)
        raw=receipts[case["receipt_id"]]
        measured=json.JSONDecoder().raw_decode(raw["stderr"].split("accounted_census_cleanup=",1)[1])[0] if fail else json.loads(raw["stdout"])
        assert case["metrics"]==measured
        checks+=1
    worst=max(result["decoder_cases"],key=lambda c:c["metrics"]["families"][c["kind"]]["allocation_probe"]["max_reservation_fraction"])
    summary["hosts"][host]={"graphs":graphs,"cases":38,"expected_decoder_errors":4,"worst_shape":worst["name"],"worst_shape_probe":worst["metrics"]["families"][worst["kind"]]["allocation_probe"]}
for path in HERE.glob("*.md"):
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding="utf-8")):
        if not target.startswith(("http:","https:","#")):
            assert (path.parent/target.split("#",1)[0]).exists(),(path,target);checks+=1
summary["audit_checks"]=checks
(HERE/"results/summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
print(json.dumps({"status":"allocation_evidence_verified","checks":checks,"blackbox_groups":140,"decoder_cases":76,"oracle_graph_runs":4,"m0":"incomplete"}))
