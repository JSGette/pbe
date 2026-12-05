"""Check retained receipts/hashes/links, independently of experiment assertions."""
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[2]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
rows=[json.loads(line) for line in (ROOT/"research/activity/actions.jsonl").read_text(encoding="utf-8").splitlines()]
starts={};finished=set();checks=0
for row in rows:
    if row["kind"]=="command_started":
        assert row["id"] not in starts;starts[row["id"]]=row
    elif row["kind"] in ("command_finished","command_reconciled"):
        assert row["id"] in starts and row["id"] not in finished
        finished.add(row["id"]);start=starts[row["id"]]
        for stream in ("stdout","stderr"):
            assert sha(ROOT/start[stream])==row[stream+"_sha256"],row["id"]
            checks+=1
        if row["kind"]=="command_reconciled":
            assert row["exit_code"] is None and row["outcome"]=="outer_exit_unavailable_nested_evidence_pass"
            assert row["retrospective"] and row["reason"]
            for name,digest in row["evidence_sha256"].items():
                assert sha(ROOT/name)==digest;checks+=1
            assert row["evidence_sha256"]
summary=json.loads((ROOT/"research/results/summary.json").read_text())
assert summary["qualification"]=="M0_INCOMPLETE"
for host,value in summary["hosts"].items():
    assert len(value["cases"])==17
    for key,case in value["cases"].items():
        raw=json.loads((ROOT/case["file"]).read_text(encoding="utf-8"))
        assert key==raw["case"] and raw["status"]==case["status"]=="diagnostic_pass"
        assert raw["m0_gate"]=="not_qualified"
        for name,digest in {**raw["source_sha256"],"PROTOCOL.md":raw["protocol_sha256"]}.items():
            assert sha(ROOT/"research/source-snapshots"/digest/name)==digest;checks+=1
    extra=json.loads((ROOT/f"research/results/{host}-supplement.json").read_text())
    assert extra["independent_seeds"]["data"]["checks"]==100000
    assert extra["exact_scale"]["data"]["unrelated_collected"]==1000000
    assert len(extra["crash"]["data"]["kill_points"])==4
    for sample in extra["exact_scale"]["data"]["samples"]:
        assert "edges" not in sample["access"]["table_reads"]
        assert set(sample["access"]["table_writes"])<={"pins"}
        assert sample["access"]["source_open_attempts"]==0 and not sample["extra_python_io_attempts"]
        checks+=1
lock=json.loads((ROOT/"conformance/bazel-9.3.3.lock.json").read_text())
for host,key in (("windows","windows_x86_64_sha256"),("wsl","linux_x86_64_sha256")):
    env=json.loads((ROOT/f"research/results/{host}-environment.json").read_text())
    assert env["binaries"]["bazel"]["sha256"]==lock["oracle"][key];checks+=1
assert sha(ROOT/"docs/architecture/sources/RFC-001-v0.4.pdf")=="f249320524d1eca25e005436e183a0d1a25017c728319f3cb6d685fa61adfbd0"
for name in ("README.md","research/REPORT.md","research/REPLAY.md","docs/architecture/RFC-001.md"):
    path=ROOT/name
    for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding="utf-8")):
        if target.startswith(("https:","http:","#")):continue
        assert (path.parent/target.split("#",1)[0]).exists(),(name,target)
        checks+=1
pending=[starts[k]["action"] for k in starts.keys()-finished]
assert all(x in ("verify-evidence",) for x in pending),pending
print(json.dumps({"checks":checks,"journal_rows":len(rows),"completed_commands":sum(r["kind"]=="command_finished" for r in rows),
                  "reconciled_commands":sum(r["kind"]=="command_reconciled" for r in rows),
                  "pending_self_check":pending,"authoritative_diagnostics":34,"status":"evidence_verified","m0":"incomplete"}))
