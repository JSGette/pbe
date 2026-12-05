"""Audit immutable evidence; add --require-current-source to compare live sources."""
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"))
from measure import sha
sys.path.insert(0,str(HERE))
from summarize import summarize, compiler_summary

checks=0
def load(path):return json.loads(path.read_text(encoding="utf-8"))
def sources(folder,metadata,current):
    global checks
    for name,digest in metadata["source_sha256"].items():
        normalized=name.replace("\\","/")
        assert sha(folder/"sources"/digest/Path(normalized).name)==digest
        if current and "--require-current-source" in sys.argv:assert sha(ROOT/normalized)==digest,normalized
        checks+=1

def commands(folder):
    global checks
    starts={};ends={}
    for row in map(json.loads,(folder/"commands.jsonl").read_text(encoding="utf-8").splitlines()):
        if row["kind"] in ("start","parallel_start","hold_start"):
            assert row["id"] not in starts;starts[row["id"]]=row
        elif row["kind"] in ("finish","parallel_finish","hold_finished"):
            assert row["id"] in starts and row["id"] not in ends;ends[row["id"]]=row
            if row["kind"]=="parallel_finish":
                assert sha(folder/row["stdout_path"])==row["stdout_sha256"]
                assert sha(folder/(row["id"]+".stderr.txt"))==row["stderr_sha256"]
            elif row["kind"]=="finish" and row["exit_code"]==0:
                value=json.loads(row["stdout"])
                if value["command"] in ("consume","consume-bounded","exact","warm"):
                    assert value["source_host_access_attempts"]==0
                    for sample in value["samples"]:
                        access=sample["lookup"]["sql_access"]
                        assert not access["denied"] and "edges" not in access["reads"] and set(access["writes"])<={"leases"}
                if value["command"]=="consume-bounded":
                    accounting=value["result"]["accounting"]
                    assert accounting["after_drop"]["used"]==0
                    assert accounting["budget"]["peak"]<=accounting["budget"]["limit"]==8388608
                checks+=1
    assert starts.keys()==ends.keys()
    checks+=len(ends);return ends

summary=load(HERE/"results/summary.json")
assert summary["qualification"]=="EXPLICIT_RECORD_DOMAIN_PASS_M0_INCOMPLETE"
manifests=[]
for host in ("windows","wsl"):
    for version in ("v1","v2"):
        folder=HERE/f"results/{host}-check-{version}"
        correct=load(folder/"check.json");sources(folder,correct,current=False)
        assert correct["status"]=="pass" and correct["base_groups"]==21 and len(correct["accounting_checks"])==14
        sources(folder/"base",load(folder/"base/inputs.json"),current=False)
        commands(folder);commands(folder/"base")
    concurrency=correct["concurrency"]
    assert concurrency["producers"]==4 and concurrency["parallel_collectors"]==8
    assert concurrency["recovered"]["reaped_leases"]==1 and concurrency["recovered"]["removed_records"]==0
    assert all(concurrency["final_counts"][k]==0 for k in ("records","edges","bindings","leases"))
    folder=HERE/f"results/{host}-bench-v1";raw=load(folder/"benchmark.json")
    sources(folder,raw,current=False);receipts=commands(folder)
    assert raw["status"]=="pass" and raw["binary_sha256"]==correct["binary_sha256"] and raw["oracle_sha256"]==correct["oracle_sha256"]
    assert raw["correctness_sha256"]==sha(HERE/f"results/{host}-check-v2/check.json")
    assert len(raw["pairs"])==10
    manifest=load(folder/"input-manifest.json");manifests.append(manifest)
    assert sha(folder/"input-manifest.json")==raw["input_manifest_sha256"]
    oracle=load(folder/"oracle.json");assert oracle["exit_code"]==0
    for i,pair in enumerate(raw["pairs"]):
        assert pair["order"]==(["existing","bounded"] if i%2==0 else ["bounded","existing"])
        for mode in ("existing","bounded"):
            row=pair[mode]
            assert {k:v for k,v in row.items() if k!="value"}=={k:v for k,v in receipts[row["id"]].items() if k!="utc"}
            assert json.loads(row["stdout"])==row["value"]
            assert row["value"]["result"]["materialized_files"]==2000
            assert row["os_peak_rss_bytes_at_completion"]>0
            if mode=="existing":assert row["value"]["result"]["provider"]==oracle["providers"]["bundle"]
            else:
                a=row["value"]["result"]["accounting"]
                assert a["evictions"]>0 and a["after_drop"]["used"]==0 and a["budget"]["peak"]<=8388608
            checks+=1
    census=raw["census"]
    assert census["unique_records"]==2081 and census["after_drop"]["used"]==0
    assert sum(f["loads"] for f in census["families"].values())==2081
    assert all(f["decoded_capacity_bytes"]==f["decoded_value_bytes"] for f in census["families"].values())
    assert summary["hosts"][host]==summarize(host)
    # User-requested optimized profile is the current authoritative build.
    folder=HERE/f"results/{host}-perf-check-v1";optimized_check=load(folder/"check.json")
    assert optimized_check["status"]=="pass" and optimized_check["base_groups"]==21 and len(optimized_check["accounting_checks"])==14
    sources(folder,optimized_check,current=True);commands(folder)
    sources(folder/"base",load(folder/"base/inputs.json"),current=True);commands(folder/"base")
    folder=HERE/f"results/{host}-perf-bench-v1";optimized=load(folder/"benchmark.json")
    sources(folder,optimized,current=True);receipts=commands(folder)
    assert optimized["status"]=="pass" and optimized["binary_sha256"]==optimized_check["binary_sha256"]
    assert optimized["correctness_sha256"]==sha(HERE/f"results/{host}-perf-check-v1/check.json")
    assert load(folder/"input-manifest.json")==manifest and sha(folder/"input-manifest.json")==optimized["input_manifest_sha256"]
    assert len(optimized["pairs"])==10
    for i,pair in enumerate(optimized["pairs"]):
        assert pair["order"]==(["existing","bounded"] if i%2==0 else ["bounded","existing"])
        for mode in ("existing","bounded"):
            row=pair[mode]
            assert {k:v for k,v in row.items() if k!="value"}=={k:v for k,v in receipts[row["id"]].items() if k!="utc"}
            assert row["value"]==json.loads(row["stdout"]) and row["value"]["result"]["materialized_files"]==2000
            checks+=1
    assert optimized["census"]["unique_records"]==2081 and optimized["census"]["after_drop"]["used"]==0
    assert summary["optimized"][host]==summarize(host,"perf")
    folder=HERE/f"results/{host}-compiler-pairs-v1";comparison=load(folder/"comparison.json")
    sources(folder,comparison,current=True)
    assert comparison["status"]=="pass" and len(comparison["pairs"])==10
    assert comparison["binary_sha256"]=={"release":correct["binary_sha256"],"perf":optimized_check["binary_sha256"]}
    assert comparison["correctness_sha256"]=={"release":sha(HERE/f"results/{host}-check-v2/check.json"),"perf":sha(HERE/f"results/{host}-perf-check-v1/check.json")}
    receipts={m:commands(folder/m) for m in ("release","perf")}
    for i,pair in enumerate(comparison["pairs"]):
        assert pair["order"]==(["release","perf"] if i%2==0 else ["perf","release"])
        for mode in ("release","perf"):
            row=pair[mode];assert json.loads(row["stdout"])==row["value"]
            assert row["stdout"]==receipts[mode][row["id"]]["stdout"]
            assert row["value"]["result"]["materialized_files"]==2000
            checks+=1
    assert summary["compiler_comparison"][host]==compiler_summary(host)
assert manifests[0]==manifests[1]
for path in HERE.glob("*.md"):
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding="utf-8")):
        if not target.startswith(("http:","https:","#")):
            assert (path.parent/target.split("#",1)[0]).exists(),(path,target);checks+=1
print(json.dumps({"status":"accounting_evidence_verified","checks":checks,"final_blackbox_groups":70,"design_pairs_across_profiles":40,"compiler_pairs":20,"fresh_measured_consumers":120,"m0":"incomplete"}))
