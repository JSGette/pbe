"""Authorized PoC publication; self-certifying Git actions have external receipts."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
BRANCH="poc/m0-benchmarks-20261205";PREFIX="pbe-allocations"
sys.stdout.reconfigure(encoding="utf-8",errors="backslashreplace")
sys.stderr.reconfigure(encoding="utf-8",errors="backslashreplace")
p=argparse.ArgumentParser();p.add_argument("--outputs",required=True);p.add_argument("--resume",action="store_true");a=p.parse_args()
out=Path(a.outputs).resolve();out.mkdir(parents=True,exist_ok=True)
receipt=out/(PREFIX+"-publication-actions.jsonl");result_path=out/(PREFIX+"-publication.json")
assert not result_path.exists(),"publication already completed"
assert not receipt.exists() or a.resume,"inspect failed publication before --resume; never overwrite receipts"
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def append(row):
    with receipt.open("a",encoding="utf-8") as f:
        f.write(json.dumps({"utc":now(),**row},ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
def command(argv):
    append({"kind":"command_started","cwd":str(ROOT),"argv":argv});start=time.perf_counter()
    r=subprocess.run(argv,cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace")
    append({"kind":"command_finished","argv":argv,"exit_code":r.returncode,"wall_seconds":time.perf_counter()-start,"stdout":r.stdout,"stderr":r.stderr})
    print(r.stdout[-2000:]);print(r.stderr[-2000:]);r.check_returncode();return r.stdout.strip()
assert command(["git","branch","--show-current"])==BRANCH
plan={"utc":now(),"branch":BRANCH,"external_receipt":str(receipt),
      "policy":"non-force push, no main/SkyWalker changes; external receipt avoids self-SHA recursion",
      "commands":[
          ["git","add","--","README.md","docs/architecture/RFC-001.md","research"],
          ["git","diff","--cached","--check","--","README.md","docs/architecture/RFC-001.md","research/native","research/allocations/*.py","research/allocations/*.md","research/accounting/run.py","research/accounting/verify.py","research/slice/measure.py"],
          ["git","commit","-m","research: measure decoder allocations and validate 5000-source graphs"],
          ["git","push","origin",BRANCH],
          ["git","rev-parse","HEAD"],
          ["git","ls-remote","origin","refs/heads/"+BRANCH],
          ["git","status","--porcelain"],
      ]}
plan_path=ROOT/"research/activity/ALLOCATION_PUBLICATION_PLAN.json"
if plan_path.exists():
    assert a.resume;plan=json.loads(plan_path.read_text(encoding="utf-8"))
    append({"kind":"publication_plan_resumed","path":str(plan_path),"sha256":sha(plan_path)})
else:
    plan_path.write_text(json.dumps(plan,indent=2),encoding="utf-8")
    append({"kind":"publication_plan_written","path":str(plan_path),"sha256":sha(plan_path)})
for argv in plan["commands"][:4]:command(argv)
head=command(plan["commands"][4]);remote=command(plan["commands"][5]);status=command(plan["commands"][6])
assert head==remote.split()[0] and not status
base="https://github.com/JSGette/pbe/blob/"+head+"/"
for name in ("REPORT.md","CLOSURE.md","REPLAY.md"):
    source=ROOT/"research/allocations"/name
    def absolute_link(match):
        target=match.group(1)
        if target.startswith(("http:","https:","#")):return match.group(0)
        return "]("+base+(source.parent/target).resolve().relative_to(ROOT).as_posix()+")"
    dest=out/(PREFIX+"-"+name.lower())
    dest.write_text(re.sub(r'\]\(([^)]+)\)',absolute_link,source.read_text(encoding="utf-8")),encoding="utf-8")
    append({"kind":"deliverable_written","path":str(dest),"sha256":sha(dest)})
result={"utc":now(),"commit":head,"remote_head":remote.split()[0],"worktree":"clean",
        "branch_url":"https://github.com/JSGette/pbe/tree/"+BRANCH,"report_url":base+"research/allocations/REPORT.md",
        "rfc_url":base+"docs/architecture/RFC-001.md","journal_url":base+"research/activity/actions.jsonl",
        "allocation_study":"pass","m0":"incomplete","receipt_sha256":sha(receipt)}
result_path.write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps(result))
