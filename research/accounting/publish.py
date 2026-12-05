"""Publish the authorized native slice with external receipts for self-SHA actions."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
BRANCH = "poc/m0-benchmarks-20261205"
PREFIX = "pbe-accounting"
parser = argparse.ArgumentParser()
parser.add_argument("--outputs", required=True)
parser.add_argument("--resume", action="store_true")
args = parser.parse_args()
output = Path(args.outputs).resolve(); output.mkdir(parents=True, exist_ok=True)
receipt = output / (PREFIX + "-publication-actions.jsonl")
result_path = output / (PREFIX + "-publication.json")
if receipt.exists() and not args.resume:
    raise RuntimeError("inspect previous publication and use --resume only after a failed attempt")
if result_path.exists():
    raise RuntimeError("native publication already completed")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def append(row):
    with receipt.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"utc": now(), **row}, ensure_ascii=False) + "\n")
        file.flush(); os.fsync(file.fileno())


def command(argv):
    append({"kind": "command_started", "cwd": str(ROOT), "argv": argv})
    start = time.perf_counter()
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    append({"kind": "command_finished", "argv": argv, "exit_code": result.returncode,
            "wall_seconds": time.perf_counter() - start, "stdout": result.stdout, "stderr": result.stderr})
    # Full output is retained even when the publication adds many raw files.
    print(result.stdout[-2000:]); print(result.stderr[-2000:])
    result.check_returncode()
    return result.stdout.strip()


assert command(["git", "branch", "--show-current"]) == BRANCH
plan = {"utc": now(), "branch": BRANCH, "external_receipt": str(receipt),
        "policy": "non-force push; no main/SkyWalker mutation; receipt external to the commit it certifies",
        "commands": [
            ["git", "add", "--", "README.md", "docs/architecture/RFC-001.md", "research"],
            ["git", "diff", "--cached", "--check", "--", "README.md", "docs/architecture/RFC-001.md", "research/native", "research/accounting/*.py", "research/accounting/*.md", "research/accounting/fixture", "research/accounting/oracle.bzl"],
            ["git", "commit", "-m", "research: validate decoded budgets and optimized native builds"],
            ["git", "push", "origin", BRANCH],
            ["git", "rev-parse", "HEAD"],
            ["git", "ls-remote", "origin", "refs/heads/" + BRANCH],
            ["git", "status", "--porcelain"],
        ]}
plan_path = ROOT / "research/activity/ACCOUNTING_PUBLICATION_PLAN.json"
plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
append({"kind": "publication_plan_written", "path": str(plan_path), "sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest()})
for argv in plan["commands"][:4]:
    command(argv)
head = command(plan["commands"][4]); remote = command(plan["commands"][5]); status = command(plan["commands"][6])
assert remote.split()[0] == head and not status
base = "https://github.com/JSGette/pbe/blob/" + head + "/"
for name in ("REPORT.md", "CLOSURE.md", "REPLAY.md"):
    source = ROOT / "research/accounting" / name
    def absolute_link(match):
        target = match.group(1)
        if target.startswith(("http:", "https:", "#")):
            return match.group(0)
        return "](" + base + (source.parent / target).resolve().relative_to(ROOT).as_posix() + ")"
    destination = output / (PREFIX + "-" + name.lower())
    destination.write_text(re.sub(r'\]\(([^)]+)\)', absolute_link, source.read_text(encoding="utf-8")), encoding="utf-8")
    append({"kind": "deliverable_written", "path": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()})
result = {"utc": now(), "commit": head, "remote_head": remote.split()[0], "worktree": "clean",
          "branch_url": "https://github.com/JSGette/pbe/tree/" + BRANCH,
          "report_url": base + "research/accounting/REPORT.md", "rfc_url": base + "docs/architecture/RFC-001.md",
          "journal_url": base + "research/activity/actions.jsonl", "accounting": "pass", "m0": "incomplete",
          "receipt_sha256": hashlib.sha256(receipt.read_bytes()).hexdigest()}
result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result))
