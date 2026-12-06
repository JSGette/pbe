"""Append-only action journal and command runner for this research campaign.

No shell interpolation. Raw command output is retained, never silently truncated.
Only task commands without secrets may use this public evidence logger.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
ACTIVITY = ROOT / "research" / "activity"


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def append(row):
    ACTIVITY.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    # Windows append can seek to EOF separately from the write. Serialize writers,
    # including multi-write UTF-8 records; readers need not take this short lock.
    with (ACTIVITY / "actions.jsonl").open("a+b", buffering=0) as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0, os.SEEK_END)
            remaining = memoryview(payload)
            while remaining:
                written = f.write(remaining)
                if not written:
                    raise OSError("journal write made no progress")
                remaining = remaining[written:]
            os.fsync(f.fileno())
        finally:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def note(action, detail, *, retrospective=False, paths=()):
    files = {}
    for name in paths:
        p = ROOT / name
        files[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    row = {"id": uuid.uuid4().hex, "recorded_at_utc": now(), "kind": "note",
           "action": action, "detail": detail, "retrospective": retrospective,
           "file_sha256": files}
    append(row)
    return row


def run(argv, *, cwd=None, timeout=600, action="command"):
    if not argv:
        raise ValueError("empty command")
    ident = uuid.uuid4().hex
    ACTIVITY.mkdir(parents=True, exist_ok=True)
    logs = ACTIVITY / "logs"
    logs.mkdir(exist_ok=True)
    out = logs / (ident + ".stdout.txt")
    err = logs / (ident + ".stderr.txt")
    record = {"id": ident, "kind": "command_started", "action": action,
              "started_at_utc": now(), "argv": list(argv),
              "cwd": str(Path(cwd or ROOT).resolve()), "timeout_seconds": timeout,
              "stdout": str(out.relative_to(ROOT)).replace("\\", "/"),
              "stderr": str(err.relative_to(ROOT)).replace("\\", "/")}
    append(record)
    start = time.perf_counter()
    timed_out = False
    with out.open("wb") as fo, err.open("wb") as fe:
        try:
            process = subprocess.Popen(argv, cwd=cwd or ROOT, stdout=fo, stderr=fe)
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                # Commands must own their child lifetime; research workers also
                # have per-case deadlines. This runner only terminates its child.
                process.kill()
                code = process.wait()
        except OSError as exc:
            fe.write(str(exc).encode("utf-8"))
            code = 127
    result = {"id": ident, "kind": "command_finished", "finished_at_utc": now(),
              "exit_code": code, "timed_out": timed_out,
              "wall_seconds": time.perf_counter() - start,
              "stdout_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
              "stderr_sha256": hashlib.sha256(err.read_bytes()).hexdigest()}
    append(result)
    # Preserve full files; keep console output small and useful.
    print(json.dumps({**record, **result}, ensure_ascii=False),flush=True)
    for path in (out, err):
        data = path.read_bytes()
        if data:
            print(data[-10000:].decode("utf-8", errors="replace"))
    return code


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--action", required=True)
    parser.add_argument("--note")
    parser.add_argument("--retrospective", action="store_true")
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--cwd")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.note is not None:
        print(json.dumps(note(args.action, args.note, retrospective=args.retrospective,
                              paths=args.path), ensure_ascii=False))
        return 0
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    return run(command, cwd=args.cwd, timeout=args.timeout, action=args.action)


if __name__ == "__main__":
    sys.exit(main())
