"""Real oracle + native fresh-process closure, crash and owner-lifetime checks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import traceback

from measure import Runner,fixture,quarantine,sha
from oracle import run_oracle

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def source_snapshot(output):
    files=list((ROOT/"research/native/src/slice").glob("*.rs"))+[ROOT/"research/native/src/bin/pbe-slice.rs",ROOT/"research/native/Cargo.toml",ROOT/"research/native/Cargo.lock",HERE/"PROTOCOL.md",HERE/"oracle.py",HERE/"oracle.bzl",HERE/"check.py",HERE/"measure.py"]
    result={}
    for path in files:
        key=sha(path);dest=output/"sources"/key/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());result[str(path.relative_to(ROOT))]=key
    return result

def assert_exact(value):
    assert value["source_host_access_attempts"]==0
    for sample in value["samples"]:
        access=sample["lookup"]["sql_access"]
        assert access["denied"]==0 and "edges" not in access["reads"]
        assert set(access["writes"])<={"leases"}

def clone_db(source,dest):
    with sqlite3.connect(source) as a,sqlite3.connect(dest) as b:a.backup(b)

def check(args):
    scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
    output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=False)
    runner=Runner(args.exe,output);metadata={"binary_sha256":sha(args.exe),"oracle_sha256":sha(args.bazel),"source_sha256":source_snapshot(output)}
    (output/"inputs.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    checks=[]
    def passed(name,data):checks.append({"check":name,"data":data});runner.log({"kind":"check_passed","check":name,"data":data})
    workspace=fixture(HERE/"fixture",scratch/"workspace")
    with (workspace/"BUILD.bazel").open("a") as f:
        f.write('\nfilegroup(name="left", srcs=[":leaf"])\nfilegroup(name="right", srcs=[":leaf",":single"])\nfilegroup(name="diamond", srcs=[":left",":right"], data=[":as_data"])\n')
    targets=["leaf","single","empty","bundle","as_data","left","right","diamond"]
    oracle=run_oracle(workspace,args.bazel,scratch/"bazel-root",targets)
    (output/"oracle.json").write_text(json.dumps(oracle,indent=2),encoding="utf-8");assert oracle["exit_code"]==0,oracle["stderr"]
    runner.log({"kind":"bazel_oracle","argv":oracle["argv"],"exit_code":0,"receipt":"oracle.json"})
    expected_hashes={}
    for target,provider in oracle["providers"].items():
        expected_hashes[target]={a["path"]:sha(workspace/a["path"]) for field in ("files","default_runfiles","data_runfiles") for a in provider[field]}
    db=scratch/"store.db";produce=runner.call(["produce","--db",db,"--workspace",workspace,"--targets",",".join(targets)])["value"]
    context=produce["context"]
    again=runner.call(["produce","--db",db,"--workspace",workspace,"--targets",",".join(targets)])["value"]
    assert again["context"]==context and again["roots"]==produce["roots"]
    old_workspace=quarantine(workspace,scratch,runner.log)
    for target in targets:
        out=scratch/("restored-"+target)
        value=runner.call(["consume","--db",db,"--context",context,"--label","//:"+target,"--out",out])["value"]
        assert_exact(value);assert value["result"]["provider"]==oracle["providers"][target],target
        assert value["result"]["digests"]==expected_hashes[target] and value["result"]["source_reads"]==0
        for field in ("files","default_runfiles","data_runfiles"):
            for artifact in oracle["providers"][target][field]:
                path=out/field/("_main/" if field!="files" else "")/artifact["path"]
                assert sha(path)==expected_hashes[target][artifact["path"]]
        passed("fresh_consumer_"+target,{"root":produce["roots"]["//:"+target],"artifact_count":value["result"]["artifact_count"]})
    passed("deterministic_same_snapshot",{"context":context})
    # Edited workspace is a new independent owned copy. Old context stays usable.
    edited=fixture(HERE/"fixture",scratch/"edited")
    (edited/"BUILD.bazel").write_bytes((old_workspace/"BUILD.bazel").read_bytes())
    (edited/"inputs/a.txt").write_text("changed snapshot\n")
    new=runner.call(["produce","--db",db,"--workspace",edited,"--targets",",".join(targets)])["value"]
    assert new["context"]!=context
    quarantine(edited,scratch,runner.log)
    old=runner.call(["consume","--db",db,"--context",context,"--label","//:bundle"])["value"]
    changed=runner.call(["consume","--db",db,"--context",new["context"],"--label","//:bundle"])["value"]
    assert old["result"]["digests"]["inputs/a.txt"]!=changed["result"]["digests"]["inputs/a.txt"]
    assert old["result"]["digests"]==expected_hashes["bundle"]
    passed("old_new_context_isolation",{"old":context,"new":new["context"]})
    runner.call(["exact","--db",db,"--context","wrong-context","--label","//:bundle"],expect=1)
    revoked=scratch/"revoked.db";clone_db(db,revoked)
    runner.call(["revoke","--db",revoked,"--context",context,"--label","//:bundle"])
    runner.call(["exact","--db",revoked,"--context",context,"--label","//:bundle"],expect=1)
    for kind in ("root","blob"):
        damaged=scratch/(kind+"-corrupt.db");clone_db(db,damaged)
        with sqlite3.connect(damaged) as conn:
            if kind=="root":conn.execute("UPDATE records SET data=X'00' WHERE id=?",(produce["roots"]["//:bundle"],))
            else:conn.execute("UPDATE records SET data=X'00' WHERE kind='blob'")
        runner.call(["consume","--db",damaged,"--context",context,"--label","//:bundle"],expect=1)
        assert runner.call(["counts","--db",damaged])["value"]["leases"]==0
    passed("miss_revoke_and_corruption",{"cases":4,"leaked_leases":0})
    wrong_binding=scratch/"wrong-binding.db";clone_db(db,wrong_binding)
    with sqlite3.connect(wrong_binding) as conn:conn.execute("UPDATE bindings SET root=? WHERE context=? AND label='//:bundle'",(produce["roots"]["//:single"],context))
    runner.call(["consume","--db",wrong_binding,"--context",context,"--label","//:bundle"],expect=1)
    assert runner.call(["counts","--db",wrong_binding])["value"]["leases"]==0
    passed("binding_identity_substitution_rejected",{})
    missing_lock=scratch/"missing-lock.db";clone_db(db,missing_lock)
    with sqlite3.connect(missing_lock) as conn:
        conn.execute("DELETE FROM bindings");conn.execute("INSERT INTO leases VALUES (?,?)",("bad-0",produce["roots"]["//:bundle"]))
    runner.call(["gc","--db",missing_lock],expect=1)
    assert runner.call(["counts","--db",missing_lock])["value"]["records"]>0
    passed("missing_lease_file_fails_closed",{})
    orphan_db=scratch/"orphan-lock.db";clone_db(db,orphan_db)
    runner.call(["exact","--db",orphan_db,"--context",context,"--label","//:bundle"],expect=70,env={"PBE_SLICE_FAILPOINT":"after_lockfile"})
    assert len(list(orphan_db.with_suffix(".leases").iterdir()))==1
    runner.call(["gc","--db",orphan_db]);assert not list(orphan_db.with_suffix(".leases").iterdir())
    passed("prepublication_orphan_lock_reclaimed",{})
    cases={
        "unknown_attribute":'filegroup(name="bad", srcs=[], output_group="x")',
        "glob":'filegroup(name="bad", srcs=glob(["*"]))',
        "cycle":'filegroup(name="bad",srcs=[":other"])\nfilegroup(name="other",srcs=[":bad"])',
        "missing":'filegroup(name="bad",srcs=["missing.txt"])',
        "escape":'filegroup(name="bad",srcs=["../escape"])',
        "duplicate":'filegroup(name="bad")\nfilegroup(name="bad")',
        "wrong_type":'filegroup(name="bad",srcs="inputs/a.txt")',
        "external":'filegroup(name="bad",srcs=["@other//:a"])',
        "unknown_rule":'genrule(name="bad",outs=["o"],cmd="echo")',
    }
    for label,source in cases.items():
        ws=scratch/("negative-"+label);ws.mkdir();(ws/"BUILD.bazel").write_text(source)
        runner.call(["produce","--db",scratch/(label+".db"),"--workspace",ws,"--targets","bad"],expect=1)
    passed("explicit_rejection",{"cases":list(cases)})
    # Publication faults are real exits in Rust, without unwinding/rollback code.
    for stage in ("after_record","after_edges","before_commit","after_commit"):
        fault_db=scratch/(stage+".db")
        runner.call(["produce","--db",fault_db,"--workspace",old_workspace,"--targets","bundle"],expect=71 if stage=="after_commit" else 70,env={"PBE_SLICE_FAILPOINT":stage})
        counts=runner.call(["counts","--db",fault_db])["value"]
        assert counts["bindings"]==(1 if stage=="after_commit" else 0)
        if stage!="after_commit":assert counts["records"]==counts["edges"]==0
        else:
            with sqlite3.connect(fault_db) as conn:ctx=conn.execute("SELECT context FROM bindings").fetchone()[0]
            value=runner.call(["consume","--db",fault_db,"--context",ctx,"--label","//:bundle"])["value"]
            assert value["result"]["provider"]==oracle["providers"]["bundle"]
        passed("atomic_"+stage,counts)
    # Two independent process owners: recover one dead owner without touching live owner.
    lease_db=scratch/"owners.db"
    sealed=runner.call(["produce","--db",lease_db,"--workspace",old_workspace,"--targets","bundle"])["value"]
    ctx=sealed["context"];a=runner.hold(lease_db,ctx,"//:bundle");b=runner.hold(lease_db,ctx,"//:bundle")
    try:
        runner.call(["unbind","--db",lease_db,"--context",ctx,"--label","//:bundle"])
        first=runner.call(["gc","--db",lease_db])["value"];assert first["reaped_leases"]==first["removed_records"]==0
        runner.finish_hold(a,kill=True);a=None
        second=runner.call(["gc","--db",lease_db])["value"];assert second["reaped_leases"]==1 and second["removed_records"]==0
        live=runner.finish_hold(b);b=None;assert live["result"]["provider"]==oracle["providers"]["bundle"]
        final=runner.call(["gc","--db",lease_db])["value"];assert final["removed_records"]>0
        assert runner.call(["counts","--db",lease_db])["value"]["records"]==0
    finally:
        if a is not None:runner.finish_hold(a,kill=True)
        if b is not None:runner.finish_hold(b,kill=True)
    passed("dead_owner_recovered_live_owner_preserved",{"first":first,"second":second,"last":final})
    sealed=runner.call(["produce","--db",lease_db,"--workspace",old_workspace,"--targets","bundle"])["value"]
    a=runner.hold(lease_db,sealed["context"],"//:bundle")
    runner.call(["unbind","--db",lease_db,"--context",sealed["context"],"--label","//:bundle"])
    runner.finish_hold(a,kill=True)
    last=runner.call(["gc","--db",lease_db])["value"]
    assert last["reaped_leases"]==1 and runner.call(["counts","--db",lease_db])["value"]["records"]==0
    passed("subsequent_owner_crash_reclaimed",last)
    with sqlite3.connect(db) as conn:
        census=conn.execute("SELECT kind,count(*),sum(length(data)),sum(length(refs)) FROM records GROUP BY kind ORDER BY kind").fetchall()
    result={"status":"pass","checks":checks,"record_census":census,"metadata":metadata,"scope":"declared DefaultInfo/filegroup closure only; full M0 remains incomplete"}
    (output/"correctness.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({"status":"pass","checks":len(checks),"output":str(output)}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--exe",required=True);p.add_argument("--bazel",required=True);p.add_argument("--scratch",required=True);p.add_argument("--output",required=True);args=p.parse_args()
    try:check(args)
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True)
        (Path(args.output)/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8")
        raise
