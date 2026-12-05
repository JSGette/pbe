"""Registered serial full-cost native slice measurement; no latency qualification."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import traceback

from check import ROOT, HERE, source_snapshot, assert_exact
from measure import Runner, quarantine, sha
from oracle import run_oracle


def workload(path):
    path.mkdir(parents=True)
    (path / "MODULE.bazel").write_bytes(b'module(name="pbe_native_slice")\n')
    (path / "inputs").mkdir()
    rules = []
    for group in range(10):
        sources = []
        for item in range(100):
            name = f"inputs/g{group:02d}-{item:03d}.txt"
            data = (f"pbe-native-slice/{group}/{item}\n".encode() * 32)[:256]
            (path / name).write_bytes(data)
            sources.append(name)
        rules.append(f'filegroup(name="g{group}", srcs={json.dumps(sources[:99])}, data={json.dumps(sources[99:])})')
    rules.append('filegroup(name="bundle", srcs=' + json.dumps([f":g{i}" for i in range(10)]) + ')')
    (path / "BUILD.bazel").write_bytes(("\n".join(rules) + "\n").encode())
    return {str(p.relative_to(path)).replace("\\", "/"): sha(p) for p in sorted(path.rglob("*")) if p.is_file()}


def validate(value, provider, hashes, destination):
    assert_exact(value)
    assert value["result"]["provider"] == provider
    assert value["result"]["digests"] == hashes
    for field in ("files", "default_runfiles", "data_runfiles"):
        for artifact in provider[field]:
            target = destination / field / ("_main" if field != "files" else "") / artifact["path"]
            assert sha(target) == hashes[artifact["path"]]


def run(args):
    correctness = json.loads(Path(args.correctness).read_text(encoding="utf-8"))
    assert correctness["status"] == "pass"
    assert correctness["metadata"]["binary_sha256"] == sha(args.exe)
    scratch = Path(args.scratch).resolve(); scratch.mkdir(parents=True, exist_ok=False)
    output = Path(args.output).resolve(); output.mkdir(parents=True, exist_ok=False)
    runner = Runner(args.exe, output)
    sources = source_snapshot(output)
    own = Path(__file__).resolve(); key = sha(own)
    dest = output / "sources" / key / own.name; dest.parent.mkdir(parents=True); dest.write_bytes(own.read_bytes())
    sources[str(own.relative_to(ROOT))] = key
    # All implementation bytes must be the ones that passed correctness.
    for path, digest in correctness["metadata"]["source_sha256"].items():
        assert sources[path] == digest, path
    template = scratch / "template"; manifest = workload(template)
    (output / "input-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    oracle_workspace = scratch / "oracle-workspace"; shutil.copytree(template, oracle_workspace)
    oracle = run_oracle(oracle_workspace, args.bazel, scratch / "bazel-root", ["bundle"])
    (output / "oracle.json").write_text(json.dumps(oracle, indent=2), encoding="utf-8")
    runner.log({"kind": "bazel_oracle", "argv": oracle["argv"], "exit_code": oracle["exit_code"]})
    assert oracle["exit_code"] == 0, oracle["stderr"]
    provider = oracle["providers"]["bundle"]
    hashes = {a["path"]: manifest[a["path"]] for field in ("files", "default_runfiles", "data_runfiles") for a in provider[field]}
    assert len(hashes) == 1000
    runs = []
    for index in range(10):
        workspace = scratch / f"workspace-{index}"; shutil.copytree(template, workspace)
        db = scratch / f"store-{index}.db"
        producer = runner.call(["produce", "--db", db, "--workspace", workspace, "--targets", "bundle"])
        context = producer["value"]["context"]
        quarantine(workspace, scratch, runner.log)
        destination = scratch / f"restored-{index}"
        consumer = runner.call(["consume", "--db", db, "--context", context, "--label", "//:bundle", "--out", destination])
        validate(consumer["value"], provider, hashes, destination)
        assert producer["os_peak_rss_bytes_at_completion"] and consumer["os_peak_rss_bytes_at_completion"]
        metrics = {k: producer[k] + consumer[k] for k in ("process_wall_ns", "os_process_cpu_ns", "observer_cpu_ns", "observer_handshake_ns", "observable_completion_ns")}
        metrics["max_sequential_process_peak_rss_bytes"] = max(producer["os_peak_rss_bytes_at_completion"], consumer["os_peak_rss_bytes_at_completion"])
        runs.append({"index": index, "producer": producer, "consumer": consumer, "combined": metrics, "store_file_bytes": db.stat().st_size})
        runner.log({"kind": "full_cycle_verified", "index": index, "metrics": metrics})
    fresh = []
    for _ in range(50):
        row = runner.call(["exact", "--db", db, "--context", context, "--label", "//:bundle"])
        assert_exact(row["value"]); assert row["value"]["record_reads"] == 1
        fresh.append(row)
    warm = runner.call(["warm", "--db", db, "--context", context, "--label", "//:bundle", "--count", 50])
    assert_exact(warm["value"]); assert warm["value"]["record_reads"] == 50
    with sqlite3.connect(db) as conn:
        census = conn.execute("SELECT kind,count(*),sum(length(data)),sum(length(refs)) FROM records GROUP BY kind ORDER BY kind").fetchall()
        assert conn.execute("SELECT count(*) FROM leases").fetchone()[0] == 0
    result = {"status": "pass", "platform": platform.platform(), "python": platform.python_version(), "cpu_count": os.cpu_count(),
              "binary_sha256": sha(args.exe), "oracle_sha256": sha(args.bazel), "correctness_sha256": sha(args.correctness),
              "source_sha256": sources, "input_manifest_sha256": sha(output / "input-manifest.json"),
              "full_cycles": runs, "fresh_exact": fresh, "warm_exact": warm, "record_census": census,
              "measurement_scope": "serial process sums; excludes fixture preparation, quarantine rename, oracle and post-run validation; includes producer/consumer startup, computation, IO, ack/observer and exit; OS cache not dropped"}
    (output / "benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"status": "pass", "full_cycles": len(runs), "fresh_exact": len(fresh), "warm_exact": len(warm["value"]["samples"]), "output": str(output)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("exe", "bazel", "correctness", "scratch", "output"):
        parser.add_argument("--" + key, required=True)
    args = parser.parse_args()
    try:
        run(args)
    except Exception:
        Path(args.output).mkdir(parents=True, exist_ok=True)
        (Path(args.output) / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
