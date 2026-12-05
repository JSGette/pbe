"""Finite accounting/ownership acceptance and registered paired measurements."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import traceback
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research/slice"))
from measure import Runner, quarantine, sha
from check import check as base_check, source_snapshot, assert_exact, clone_db
from benchmark import workload
from oracle import run_oracle

LIMIT = 8 * 1024**2
TARGET = 128 * 1024


def snapshot(output):
    result = source_snapshot(output)
    for path in (HERE / "run.py", HERE / "PROTOCOL.md", HERE / "build_perf.py", ROOT / "research/slice/benchmark.py"):
        digest = sha(path); dest = output / "sources" / digest / path.name
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(path.read_bytes())
        result[str(path.relative_to(ROOT)).replace("\\", "/")] = digest
    return result


def bounded(db, context, out, *, limit=LIMIT, target=TARGET):
    return ["consume-bounded", "--db", db, "--context", context, "--label", "//:bundle", "--out", out,
            "--memory-budget", limit, "--cache-bytes", target]


def assert_budget(value):
    assert_exact(value)
    result = value["result"]; account = result["accounting"]
    assert account["after_drop"]["used"] == 0
    assert account["budget"]["peak"] <= account["budget"]["limit"] == LIMIT
    assert result["source_reads"] == 0


def outputs(out, provider, hashes):
    assert json.loads((out / "provider.json").read_text(encoding="utf-8")) == provider
    for field in ("files", "default_runfiles", "data_runfiles"):
        for artifact in provider[field]:
            path = out / field / ("_main" if field != "files" else "") / artifact["path"]
            assert sha(path) == hashes[artifact["path"]]


class Concurrent:
    """Retain concurrent commands; deliberately no serial-child CPU accounting."""
    def __init__(self, runner):
        self.runner = runner; self.active = []
    def start(self, command, held=False):
        ident = uuid.uuid4().hex; argv = [self.runner.exe, *map(str, command)]
        error = (self.runner.out / (ident + ".stderr.txt")).open("wb")
        stdout_path = self.runner.out / (ident + ".stdout.txt")
        stdout = subprocess.PIPE if held else stdout_path.open("wb")
        self.runner.log({"kind": "parallel_start", "id": ident, "argv": argv, "held": held})
        process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=stdout, stderr=error)
        entry = (process, ident, error, stdout, stdout_path, held); self.active.append(entry)
        if held:
            line = self.runner.line(process); value = json.loads(line)
            assert value["event"] == "decoded_held" and value["budget"]["used"] > 0
            self.runner.log({"kind": "decoded_held", "id": ident, "receipt": value})
        return entry
    def resume(self, entry):
        entry[0].stdin.write(b"\n"); entry[0].stdin.flush()
        self.runner.log({"kind": "parallel_resume", "id": entry[1]})
    def finish(self, entry, kill=False):
        process, ident, error, stdout, stdout_path, held = entry
        if kill: process.kill()
        if process.stdin is not None: process.stdin.close(); process.stdin = None
        if held:
            # A large final JSON receipt can fill stdout before process exit.
            data = process.communicate(timeout=120)[0]; stdout_path.write_bytes(data)
        else:
            process.wait(timeout=120); stdout.close(); data = stdout_path.read_bytes()
        error.close()
        stderr = (self.runner.out / (ident + ".stderr.txt")).read_text(errors="replace")
        self.runner.log({"kind": "parallel_finish", "id": ident, "killed": kill, "exit_code": process.returncode,
                         "stdout_path": stdout_path.name, "stdout_sha256": sha(stdout_path),
                         "stderr_sha256": sha(self.runner.out / (ident + ".stderr.txt"))})
        self.active.remove(entry)
        if not kill: assert process.returncode == 0, stderr
        # A killed writer can leave an intentionally incomplete JSON receipt.
        # Keep its raw bytes, but do not mask the causal failure by parsing it.
        return json.loads(data) if data and not kill else None
    def cleanup(self):
        for entry in list(self.active): self.finish(entry, kill=True)


def correctness(args, scratch, output, runner):
    base_check(argparse.Namespace(exe=args.exe, bazel=args.bazel, scratch=scratch / "base", output=output / "base"))
    base = json.loads((output / "base/correctness.json").read_text())
    oracle = json.loads((output / "base/oracle.json").read_text())
    context = next(x["data"]["context"] for x in base["checks"] if x["check"] == "deterministic_same_snapshot")
    db = scratch / "base/store.db"; workspace = scratch / "base/workspace-quarantined"
    checks = []
    for target, provider in oracle["providers"].items():
        destination = scratch / ("bounded-" + target)
        argv = bounded(db, context, destination); argv[argv.index("//:bundle")] = "//:" + target
        row = runner.call(argv); assert_budget(row["value"])
        hashes = {a["path"]: sha(workspace / a["path"]) for field in ("files", "default_runfiles", "data_runfiles") for a in provider[field]}
        outputs(destination, provider, hashes); checks.append("bounded_oracle_" + target)
    failed = runner.call(bounded(db, context, scratch / "denied", limit=4096), expect=1)
    assert '"payload_reads":0' in failed["stderr"] and '"used":0' in failed["stderr"]
    assert runner.call(["counts", "--db", db])["value"]["leases"] == 0
    checks.append("denied_before_payload_no_lease_leak")
    tiny = runner.call(bounded(db, context, scratch / "tiny", target=1))["value"]
    assert_budget(tiny); assert tiny["result"]["accounting"]["evictions"] > 0
    provider = oracle["providers"]["bundle"]
    hashes = {a["path"]: sha(workspace / a["path"]) for field in ("files", "default_runfiles", "data_runfiles") for a in provider[field]}
    outputs(scratch / "tiny", provider, hashes); checks.append("tiny_cache_eviction_preserves_semantics")
    damaged = scratch / "bad.db"; clone_db(db, damaged)
    with sqlite3.connect(damaged) as conn: conn.execute("UPDATE records SET data=X'00' WHERE kind='blob'")
    failed = runner.call(bounded(damaged, context, scratch / "corrupt"), expect=1)
    assert '"used":0' in failed["stderr"]
    assert runner.call(["counts", "--db", damaged])["value"]["leases"] == 0
    checks.append("corruption_drops_live_decoded_owners")
    failed = runner.call(bounded(db, context, scratch / "tiny"), expect=1)
    assert '"used":0' in failed["stderr"] and runner.call(["counts", "--db", db])["value"]["leases"] == 0
    checks.append("output_error_drops_live_decoded_owners")
    census = runner.call(["census", "--db", db, "--memory-budget", LIMIT, "--cache-bytes", TARGET])["value"]
    assert census["after_drop"]["used"] == 0 and sum(x["loads"] for x in census["families"].values()) == census["unique_records"]
    checks.append("all_record_families_counted")
    # Real materialization paused with live decoded Arc owners, not only a root pin.
    template = scratch / "large"; manifest = workload(template)
    large_oracle = run_oracle(template, args.bazel, scratch / "large-bazel", ["bundle"])
    (output / "large-oracle.json").write_text(json.dumps(large_oracle, indent=2), encoding="utf-8")
    assert large_oracle["exit_code"] == 0
    db = scratch / "concurrent.db"
    sealed = runner.call(["produce", "--db", db, "--workspace", template, "--targets", "bundle"])["value"]
    context = sealed["context"]; template = quarantine(template, scratch, runner.log)
    concurrent = Concurrent(runner)
    try:
        first = concurrent.start(bounded(db, context, scratch / "killed") + ["--hold-decoded"], held=True)
        survivor = concurrent.start(bounded(db, context, scratch / "survivor") + ["--hold-decoded"], held=True)
        runner.call(["unbind", "--db", db, "--context", context, "--label", "//:bundle"])
        initial = runner.call(["gc", "--db", db])["value"]; assert initial["removed_records"] == initial["reaped_leases"] == 0
        concurrent.finish(first, kill=True)
        recovered = runner.call(["gc", "--db", db])["value"]
        assert recovered["reaped_leases"] == 1 and recovered["removed_records"] == 0
        writers = []
        for i in range(4):
            workspace = scratch / ("writer-" + str(i)); workload(workspace)
            (workspace / "inputs/g00-000.txt").write_bytes(f"concurrent edit {i}\n".encode())
            writers.append(concurrent.start(["produce", "--db", db, "--workspace", workspace, "--targets", "bundle"]))
        concurrent.resume(survivor)
        collectors = [concurrent.start(["gc", "--db", db]) for _ in range(8)]
        produced = [concurrent.finish(p) for p in writers]
        collected = [concurrent.finish(p) for p in collectors]
        surviving = concurrent.finish(survivor); assert_budget(surviving)
        outputs(scratch / "survivor", large_oracle["providers"]["bundle"], {k:v for k,v in manifest.items() if k.startswith("inputs/")})
        for value in produced: runner.call(["unbind", "--db", db, "--context", value["context"], "--label", "//:bundle"])
        final_gc = runner.call(["gc", "--db", db])["value"]
        final = runner.call(["counts", "--db", db])["value"]
        assert final["records"] == final["edges"] == final["bindings"] == final["leases"] == 0
        checks.append("decoded_owner_kill_parallel_publish_consume_gc")
    finally: concurrent.cleanup()
    return {"status":"pass", "base_groups":21, "accounting_checks":checks, "census":census,
            "concurrency":{"producers":4,"parallel_collectors":8,"killed_decoded_owners":1,"surviving_decoded_owners":1,"recovered":recovered,"last_gc":final_gc,"final_counts":final}}


def benchmark(args, scratch, output, runner):
    correctness = json.loads(Path(args.correctness).read_text(encoding="utf-8"))
    assert correctness["status"] == "pass" and correctness["binary_sha256"] == sha(args.exe)
    for name,digest in correctness["source_sha256"].items(): assert sha(ROOT / name.replace("\\", "/")) == digest
    workspace = scratch / "workspace"; manifest = workload(workspace)
    oracle = run_oracle(workspace, args.bazel, scratch / "bazel-root", ["bundle"])
    (output / "oracle.json").write_text(json.dumps(oracle,indent=2),encoding="utf-8");assert oracle["exit_code"] == 0
    (output / "input-manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    db = scratch / "store.db"; sealed = runner.call(["produce", "--db", db, "--workspace", workspace, "--targets", "bundle"])["value"]
    context = sealed["context"]; quarantine(workspace, scratch, runner.log)
    hashes = {k:v for k,v in manifest.items() if k.startswith("inputs/")}
    cycles = []
    for index in range(10):
        pair = {"index":index, "order":["existing","bounded"] if index%2==0 else ["bounded","existing"]}
        for mode in pair["order"]:
            destination = scratch / f"{mode}-{index}"
            command = bounded(db, context, destination) if mode=="bounded" else ["consume","--db",db,"--context",context,"--label","//:bundle","--out",destination]
            row = runner.call(command); value=row["value"]; assert_exact(value)
            if mode=="bounded": assert_budget(value);outputs(destination,oracle["providers"]["bundle"],hashes)
            else:
                assert value["result"]["provider"]==oracle["providers"]["bundle"] and value["result"]["digests"]==hashes
                for field in ("files","default_runfiles","data_runfiles"):
                    for artifact in oracle["providers"]["bundle"][field]: assert sha(destination/field/("_main" if field!="files" else "")/artifact["path"])==hashes[artifact["path"]]
            pair[mode]=row
        cycles.append(pair)
    census=runner.call(["census","--db",db,"--memory-budget",LIMIT,"--cache-bytes",TARGET])["value"]
    assert census["unique_records"]==2081 and census["after_drop"]["used"]==0
    return {"status":"pass","pairs":cycles,"census":census,"correctness_sha256":sha(args.correctness),"input_manifest_sha256":sha(output/"input-manifest.json"),
            "scope":"paired full fresh consumer processes; warm/unspecified OS cache; bounded streams provider.json and telemetry, existing emits full provider/digests to stdout; materialized application files identical; includes ACK and exit"}


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("phase",choices=["check","benchmark"])
    for name in ("exe","bazel","scratch","output"):parser.add_argument("--"+name,required=True)
    parser.add_argument("--correctness");args=parser.parse_args()
    output=Path(args.output).resolve()
    try:
        scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
        output.mkdir(parents=True,exist_ok=False);runner=Runner(args.exe,output)
        metadata={"binary_sha256":sha(args.exe),"oracle_sha256":sha(args.bazel),"source_sha256":snapshot(output)}
        (output/"inputs.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
        result=(correctness if args.phase=="check" else benchmark)(args,scratch,output,runner)
        result.update(metadata);(output/(args.phase+".json")).write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(json.dumps({"status":"pass","phase":args.phase,"output":str(output),"additional_checks":len(result.get("accounting_checks",[]))}))
    except Exception:
        output.mkdir(parents=True,exist_ok=True);(output/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8");raise
