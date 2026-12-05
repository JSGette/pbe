"""Replay immutable projection receipts; optionally tie them to the live sources."""
import argparse,hashlib,json,statistics,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT/"research"))
import run as campaign
from allocations import run as allocation
p=argparse.ArgumentParser();p.add_argument("--require-current-source",action="store_true");args=p.parse_args()
checks=0
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sources(folder,data):
    global checks
    for name,digest in data["source_sha256"].items():
        name=name.replace("\\","/")
        assert sha(folder/"sources"/digest/Path(name).name)==digest,(folder,name)
        if args.require_current_source:assert sha(ROOT/name)==digest,name
        checks+=1
def commands(folder,probe):
    global checks
    starts={};ends={}
    for row in map(json.loads,(folder/"commands.jsonl").read_text().splitlines()):
        if row["kind"] in ("start","parallel_start","hold_start"):
            assert row["id"] not in starts;starts[row["id"]]=row
        if row["kind"] in ("finish","parallel_finish","hold_finished"):
            assert row["id"] in starts and row["id"] not in ends;ends[row["id"]]=row
            if row["kind"]=="parallel_finish":
                assert sha(folder/row["stdout_path"])==row["stdout_sha256"]
                assert sha(folder/(row["id"]+".stderr.txt"))==row["stderr_sha256"]
            if row["kind"]=="finish" and row["exit_code"]==0:
                value=json.loads(row["stdout"]);campaign.sqlite(value)
                assert value["sqlite_memory"]["after_close"]["current_bytes"]==0
                if value["command"] in ("consume","consume-bounded","exact","warm"):campaign.assert_exact(value)
                if value["command"] in ("consume-bounded","census"):
                    a=value if value["command"]=="census" else value["result"]["accounting"]
                    campaign.metrics(value,"--project-records" in row["argv"],probe)
            elif row["kind"]=="finish" and "accounted_" in row["stderr"] and "sqlite_cleanup=" in row["stderr"]:
                campaign.failed(row,probe)
            checks+=1
    assert starts.keys()==ends.keys(),folder
    return ends
def stats(values):return {"median":statistics.median(values),"min":min(values),"p95":max(values),"max":max(values)}
summary={"hosts":{},"m0":"incomplete","qualification":"FINITE_PROJECTED_RECORDS_PASS"}
for host in ("windows","wsl"):
    build_folder=HERE/f"results/{host}-build-v1";build=load(build_folder/"build.json");sources(build_folder,build);assert build["status"]=="pass"
    for name,row in zip(("normal-unit","normal","probe"),build["commands"]):
        assert row["exit_code"]==0
        for stream in ("stdout","stderr"):assert sha(build_folder/f"{name}.{stream}.txt")==row[stream+"_sha256"]
    assert "test result: ok. 11 passed" in (build_folder/"normal-unit.stdout.txt").read_text()
    journal=list(map(json.loads,(ROOT/"research/activity/actions.jsonl").read_text(encoding="utf-8").splitlines()))
    starts={r["id"]:r for r in journal if r["kind"]=="command_started"}
    units=[{**starts[r["id"]],**r} for r in journal if r["kind"]=="command_finished" and starts[r["id"]]["action"]==host+"-projection-probe-unit"]
    assert len(units)==1 and units[0]["exit_code"]==0
    unit=units[0];assert sha(ROOT/unit["stdout"])==unit["stdout_sha256"] and sha(ROOT/unit["stderr"])==unit["stderr_sha256"]
    assert "test result: ok. 15 passed" in (ROOT/unit["stdout"]).read_text(encoding="utf-8")
    for profile in ("normal","probe"):
        folder=HERE/f"results/{host}-{profile}-check-v1";data=load(folder/"check.json");sources(folder,data)
        assert data["status"]=="pass" and data["groups"]==70 and data["probe"]==(profile=="probe")
        assert data["binary_sha256"]==build["binaries"][profile]["sha256"]
        for mode in ("full","projected"):
            child=folder/mode;value=data["modes"][mode]
            assert value==load(child/"check.json") and value["base_groups"]==21 and len(value["accounting_checks"])==14
            sources(child/"base",load(child/"base/inputs.json"));commands(child,profile=="probe");commands(child/"base",profile=="probe")
            c=value["concurrency"];assert c["producers"]==4 and c["parallel_collectors"]==8
            assert c["recovered"]["reaped_leases"]==1 and all(c["final_counts"][k]==0 for k in ("records","edges","bindings","leases"))
    folder=HERE/f"results/{host}-study-v1";study=load(folder/"study.json");sources(folder,study);receipts=commands(folder,True)
    correct=HERE/f"results/{host}-probe-check-v1/check.json"
    assert study["correctness_sha256"]==sha(correct) and study["binary_sha256"]==load(correct)["binary_sha256"]
    graphs=[]
    assert [g["files"] for g in study["graphs"]]==[1000,5000,10000]
    for graph in study["graphs"]:
        n=graph["files"];assert graph["counts"]["leases"]==0
        assert sha(folder/f"manifest-{n}.json")==graph["manifest_sha256"] and sha(folder/f"oracle-{n}.json")==graph["oracle_sha256"]
        assert load(folder/f"oracle-{n}.json")["exit_code"]==0
        item={"files":n,"modes":{}}
        for mode in ("full","projected"):
            row=graph["modes"][mode];values={}
            for kind in ("consume","census"):
                receipt=row[kind];assert receipt["stdout"]==receipts[receipt["id"]]["stdout"]
                values[kind]=json.loads(receipt["stdout"])
            a=values["consume"]["result"]["accounting"];c=values["census"]
            assert values["consume"]["result"]["materialized_files"]==2*n
            assert c["families"]["context"]["projected_source_entries"]==(n if mode=="projected" else 0)
            assert sum(x["loads"] for x in c["families"].values())==c["unique_records"]
            item["modes"][mode]={"budget_peak":a["budget"]["peak"],"context":c["families"]["context"],"depset":c["families"]["depset"],"sqlite":values["consume"]["sqlite_memory"],"records":c["unique_records"]}
        if n>1000:
            reject=graph["rejection"];assert reject["exit_code"]==1 and reject["stderr"]==receipts[reject["id"]]["stderr"]
            assert "request exceeds byte-domain limit" in reject["stderr"] and campaign.failed(reject,True)["payload_reads"]==2
        graphs.append(item);checks+=1
    shapes=list(campaign.shapes());assert len(shapes)==len(study["cases"])==39
    for case,(name,kind,original,refs,fail,tamper) in zip(study["cases"],shapes):
        raw=original.replace(b"alpha",b"omega",1) if tamper else original
        assert case["name"]==name and case["kind"]==kind and case["expected_error"]==fail
        assert case["data_sha256"]==hashlib.sha256(raw).hexdigest() and case["refs_sha256"]==hashlib.sha256(b"[]" if refs is None else refs).hexdigest()
        assert case["id"]==allocation.identity(kind,original,[])
        row=receipts[case["receipt_id"]];assert row["exit_code"]==int(fail)
        measured=campaign.failed(row,True) if fail else json.loads(row["stdout"])
        assert measured==case["metrics"];allocation.observed(measured);checks+=1
    folder=HERE/f"results/{host}-pairs-v1";paired=load(folder/"benchmark.json");sources(folder,paired);receipts=commands(folder,False)
    correct=HERE/f"results/{host}-normal-check-v1/check.json"
    assert paired["correctness_sha256"]==sha(correct) and paired["binary_sha256"]==load(correct)["binary_sha256"] and not paired["probe"]
    assert len(paired["pairs"])==10 and sha(folder/"manifest.json")==paired["input_manifest_sha256"]
    for i,pair in enumerate(paired["pairs"]):
        assert pair["index"]==i and pair["order"]==(["full","projected"] if i%2==0 else ["projected","full"])
        for mode in ("full","projected"):
            row=pair[mode];assert row["stdout"]==receipts[row["id"]]["stdout"] and row["exit_code"]==0;checks+=1
    result={"graphs":graphs,"cases":39,"pairs":{}}
    for mode in ("full","projected"):
        rows=[pair[mode] for pair in paired["pairs"]]
        result["pairs"][mode]={key:stats([r[key] for r in rows]) for key in ("process_wall_ns","os_process_cpu_ns","os_peak_rss_bytes_at_completion")}
    result["paired_wall_full_over_projected"]=stats([x["full"]["process_wall_ns"]/x["projected"]["process_wall_ns"] for x in paired["pairs"]])
    summary["hosts"][host]=result
summary["audit_checks"]=checks
(HERE/"results/summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8",newline="\n")
print(json.dumps({"status":"projection_evidence_verified","checks":checks,"groups":280,"decoder_cases":78,"graph_runs":6,"timed_consumers":40,"m0":"incomplete"}))
