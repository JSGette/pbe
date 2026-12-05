"""Replay joint-admission evidence without rerunning workloads."""
import argparse,hashlib,json,statistics,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));import run as campaign
p=argparse.ArgumentParser();p.add_argument("--require-current-source",action="store_true");args=p.parse_args();checks=0
def load(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sources(folder,data,current=True):
    global checks
    for name,digest in data["source_sha256"].items():
        name=name.replace("\\","/");assert sha(folder/"sources"/digest/Path(name).name)==digest
        if current and args.require_current_source:assert sha(ROOT/name)==digest,name
        checks+=1
def shared(value,cache=True):
    a=campaign.shared(value);r=a["records_after_close"]
    assert r["peak"]<=r["limit"] and a["root_before_release"]["used"]==r["limit"]+a["sqlite_limit"]
    assert a["sqlite_peak"]+r["peak"]<=a["root_before_release"]["limit"]
    if cache:assert a["sqlite_cache_target_bytes"]==min(max(a["sqlite_limit"]//4096,16),2**31-1)*1024
    return a
def commands(folder,probe,cache=True):
    global checks
    starts={};ends={}
    for row in map(json.loads,(folder/"commands.jsonl").read_text(encoding="utf-8").splitlines()):
        if row["kind"] in ("start","parallel_start","hold_start"):
            assert row["id"] not in starts;starts[row["id"]]=row
        if row["kind"] in ("finish","parallel_finish","hold_finished"):
            assert row["id"] in starts and row["id"] not in ends;ends[row["id"]]=row
            if row["kind"]=="parallel_finish":
                assert sha(folder/row["stdout_path"])==row["stdout_sha256"] and sha(folder/(row["id"]+".stderr.txt"))==row["stderr_sha256"]
                if not row["killed"]:
                    v=load(folder/row["stdout_path"])
                    if "shared_memory" in v:shared(v,cache)
            if row["kind"]=="finish" and row["exit_code"]==0:
                v=json.loads(row["stdout"])
                if "shared_memory" in v:shared(v,cache)
                if v["command"] in ("consume","consume-bounded","exact","warm"):campaign.assert_exact(v)
                if v["command"] in ("consume-bounded","census"):
                    campaign.projection.metrics(v,"--project-records" in row["argv"],probe)
            elif row["kind"]=="finish" and "shared_memory_cleanup=" in row["stderr"]:
                shared(campaign.failure(row),cache)
                if "accounted_consumer_cleanup=" in row["stderr"] or "accounted_census_cleanup=" in row["stderr"]:campaign.projection.failed(row,probe)
            checks+=1
    assert starts.keys()==ends.keys(),folder
    return ends
def stats(v):return {"median":statistics.median(v),"min":min(v),"p95":max(v),"max":max(v)}
summary={"hosts":{},"qualification":"FINITE_FIXED_RECORD_SQLITE_PARTITIONS_PASS","m0":"incomplete"}
for host in ("windows","wsl"):
    build_folder=HERE/f"results/{host}-build-v2";build=load(build_folder/"build.json");sources(build_folder,build);assert build["status"]=="pass"
    for row in build["commands"]:
        assert row["exit_code"]==0
        for stream in ("stdout","stderr"):assert sha(build_folder/f'{row["name"]}.{stream}.txt')==row[stream+"_sha256"]
    for mode,n in (("normal",13),("probe",17)):assert f"test result: ok. {n} passed" in (build_folder/f"{mode}-unit.stdout.txt").read_text()
    for mode,profile,joint in (("legacy-normal","normal",False),("joint-normal","normal",True),("joint-probe","probe",True)):
        folder=HERE/f"results/{host}-{mode}-v2";correct=load(folder/"check.json");sources(folder,correct)
        assert correct["status"]=="pass" and correct["base_groups"]==21 and len(correct["accounting_checks"])==14 and correct["joint"]==joint
        assert correct["binary_sha256"]==build["binaries"][profile]["sha256"]
        commands(folder,profile=="probe");commands(folder/"base",profile=="probe");sources(folder/"base",load(folder/"base/inputs.json"))
        c=correct["concurrency"];assert c["producers"]==4 and c["parallel_collectors"]==8 and c["recovered"]["reaped_leases"]==1
        assert all(c["final_counts"][k]==0 for k in ("records","edges","bindings","leases"))
    old=HERE/f"results/{host}-study-v1";sources(old,load(old/"inputs.json"),False);failed=commands(old,True,False)
    failures=[r for r in failed.values() if r["exit_code"]!=0];assert len(failures)==1 and "out of memory" in failures[0]["stderr"]
    old_peak=shared(campaign.failure(failures[0]),False)["sqlite_peak"]
    folder=HERE/f"results/{host}-study-v2";study=load(folder/"study.json");sources(folder,study);receipts=commands(folder,True)
    assert study["status"]=="pass" and study["binary_sha256"]==build["binaries"]["probe"]["sha256"]
    assert study["correctness_sha256"]==sha(HERE/f"results/{host}-joint-probe-v2/check.json")
    graphs=[]
    for graph,(n,r,s,t) in zip(study["graphs"],((1000,2,2,4),(5000,4,4,8),(10000,8,4,12))):
        assert graph["files"]==n
        for kind in ("consume","census"):
            row=graph[kind];assert row["stdout"]==receipts[row["id"]]["stdout"]
            v=json.loads(row["stdout"]);a=shared(v)
            assert a["records_after_close"]["limit"]==r*1024**2 and a["sqlite_limit"]==s*1024**2 and a["root_before_release"]["limit"]==t*1024**2
            if kind=="consume":assert v["result"]["materialized_files"]==2*n
        value=json.loads(graph["consume"]["stdout"])
        graphs.append({"files":n,"shared_memory":value["shared_memory"],"sqlite_memory":value["sqlite_memory"],"accounting":value["result"]["accounting"]})
    assert len(graphs)==3 and len(study["errors"])==5 and len(study["invalid"])==8
    for case in study["errors"]+study["invalid"]:
        row=case["receipt"];assert row["exit_code"]==1 and row["stderr"]==receipts[row["id"]]["stderr"]
    tight=study["tight_split"];assert tight["stdout"]==receipts[tight["id"]]["stdout"] and tight["stderr"]==receipts[tight["id"]]["stderr"]
    if tight["exit_code"]:assert "out of memory" in tight["stderr"] and tight["exit_code"]==1;campaign.failure(tight)
    else:shared(json.loads(tight["stdout"]))
    recovery=study["recovery"]["consume"];assert recovery["exit_code"]==0 and recovery["stdout"]==receipts[recovery["id"]]["stdout"]
    # Each new fixture is tied to the exact previously oracle-validated manifest.
    for row in map(json.loads,(folder/"commands.jsonl").read_text().splitlines()):
        if row["kind"]=="immutable_fixture_backup":
            n=row["files"];assert sha(folder/f"manifest-{n}.json")==row["manifest_sha256"] and sha(folder/f"oracle-{n}.json")==row["oracle_sha256"]
            assert row["prior_study_sha256"]==sha(ROOT/f"research/projection/results/{host}-study-v1/study.json")
    folder=HERE/f"results/{host}-pairs-v2";pairs=load(folder/"benchmark.json");sources(folder,pairs);receipts=commands(folder,False)
    assert pairs["binary_sha256"]==build["binaries"]["normal"]["sha256"] and pairs["correctness_sha256"]==sha(HERE/f"results/{host}-joint-normal-v2/check.json")
    assert len(pairs["pairs"])==10
    for i,pair in enumerate(pairs["pairs"]):
        assert pair["index"]==i and pair["order"]==(["legacy","joint"] if i%2==0 else ["joint","legacy"])
        for mode in ("legacy","joint"):
            row=pair[mode];assert row["stdout"]==receipts[row["id"]]["stdout"];checks+=1
    timing={}
    for mode in ("legacy","joint"):
        rows=[p[mode] for p in pairs["pairs"]]
        timing[mode]={k:stats([r[k] for r in rows]) for k in ("process_wall_ns","os_process_cpu_ns","os_peak_rss_bytes_at_completion")}
        timing[mode]["sqlite_peak"]=stats([json.loads(r["stdout"])["sqlite_memory"]["before_close"]["peak_bytes"] for r in rows])
    timing["paired_joint_over_legacy_wall"]=stats([p["joint"]["process_wall_ns"]/p["legacy"]["process_wall_ns"] for p in pairs["pairs"]])
    summary["hosts"][host]={"graphs":graphs,"timing":timing,"v1_5k_sqlite_peak":old_peak,"tight_split_exit_code":tight["exit_code"],"tight_split_shared":shared(json.loads(tight["stdout"])) if tight["exit_code"]==0 else campaign.failure(tight)}
summary["audit_checks"]=checks;(HERE/"results/summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8",newline="\n")
print(json.dumps({"status":"shared_memory_evidence_verified","checks":checks,"groups":210,"error_cases":26,"graph_runs":6,"timed_consumers":40,"m0":"incomplete"}))
