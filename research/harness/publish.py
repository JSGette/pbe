"""Final authorized publication; its receipts live outside the commit they certify.

No force push, no main/SkyWalker mutation. Every git action has start/end receipts.
The immutable in-branch plan points to the user-facing external receipt; this
avoids an infinite series of commits trying to include their own final push log.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[2]
BRANCH="poc/m0-benchmarks-20261205"
parser=argparse.ArgumentParser();parser.add_argument("--outputs",required=True);parser.add_argument("--resume",action="store_true");args=parser.parse_args()
output=Path(args.outputs).resolve();output.mkdir(parents=True,exist_ok=True)
receipt=output/"pbe-publication-actions.jsonl"
if receipt.exists() and not args.resume:raise RuntimeError("use --resume to append to failed publication evidence")
if (output/"pbe-publication.json").exists():raise RuntimeError("publication already completed; inspect receipt before any new action")
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def append(row):
    import os
    with receipt.open("a",encoding="utf-8") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
def command(argv):
    append({"kind":"command_started","utc":now(),"cwd":str(ROOT),"argv":argv});start=time.perf_counter()
    p=subprocess.run(argv,cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace")
    append({"kind":"command_finished","utc":now(),"argv":argv,"exit_code":p.returncode,
            "wall_seconds":time.perf_counter()-start,"stdout":p.stdout,"stderr":p.stderr})
    print(p.stdout);print(p.stderr);p.check_returncode();return p.stdout.strip()
assert command(["git","branch","--show-current"])==BRANCH
plan={"utc":now(),"branch":BRANCH,"receipt":str(receipt),"policy":"non-force push only; final receipt external to self-certified commit",
    "commands":[["git","add","--",".gitattributes",".gitignore","README.md","docs","conformance","research"],
                ["git","diff","--cached","--check","--",".gitignore","README.md","docs/architecture/RFC-001.md","conformance","research/harness","research/poc","research/native","research/REPORT.md","research/REPLAY.md","research/PROTOCOL.md","research/SUPPLEMENT-PROTOCOL.md"],
                ["git","commit","-m","research: publish Windows and WSL M0 diagnostic evidence"],
                ["git","push","--set-upstream","origin",BRANCH],
                ["git","rev-parse","HEAD"],["git","ls-remote","origin","refs/heads/"+BRANCH],["git","status","--porcelain"]]}
(ROOT/"research/activity/PUBLICATION_PLAN.json").write_text(json.dumps(plan,indent=2),encoding="utf-8")
for argv in plan["commands"][:4]:command(argv)
head=command(plan["commands"][4]);remote=command(plan["commands"][5]);status=command(plan["commands"][6])
assert remote.split()[0]==head and not status
result={"utc":now(),"commit":head,"remote_head":remote.split()[0],"worktree":"clean",
        "branch_url":"https://github.com/JSGette/pbe/tree/"+BRANCH,
        "report_url":"https://github.com/JSGette/pbe/blob/"+BRANCH+"/research/REPORT.md",
        "journal_url":"https://github.com/JSGette/pbe/blob/"+BRANCH+"/research/activity/actions.jsonl",
        "receipt_sha256":hashlib.sha256(receipt.read_bytes()).hexdigest(),"m0":"incomplete"}
(output/"pbe-publication.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
# Standalone local copy with GitHub links instead of broken relative links.
import re
report=(ROOT/"research/REPORT.md").read_text(encoding="utf-8")
def link(match):
    target=match.group(1)
    if target.startswith(("http:","https:","#")):return match.group(0)
    resolved=(ROOT/"research"/target).resolve().relative_to(ROOT).as_posix()
    return "]("+"https://github.com/JSGette/pbe/blob/"+BRANCH+"/"+resolved+")"
(output/"pbe-m0-report.md").write_text(re.sub(r'\]\(([^)]+)\)',link,report),encoding="utf-8")
append({"kind":"deliverables_written","utc":now(),"files":["pbe-publication.json","pbe-m0-report.md"],"head":head})
# Receipt digest is finalized after recording the deliverable action.
result["receipt_sha256"]=hashlib.sha256(receipt.read_bytes()).hexdigest()
(output/"pbe-publication.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result))
