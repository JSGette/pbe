"""Independent consistency audit of native receipts, snapshots and derived metrics."""
import json
from pathlib import Path
import re
import sys

from measure import sha
from summarize import summarize, HERE

ROOT = HERE.parents[1]
checks = 0


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def snapshots(folder, metadata, current=False):
    global checks
    for relative, digest in metadata["source_sha256"].items():
        normalized = relative.replace("\\", "/")
        snapshot = folder / "sources" / digest / Path(normalized).name
        assert sha(snapshot) == digest, snapshot
        if current:
            assert sha(ROOT / normalized) == digest, normalized
        checks += 1


def commands(folder):
    global checks
    rows = [json.loads(x) for x in (folder / "commands.jsonl").read_text(encoding="utf-8").splitlines()]
    started = {}; finished = {}
    for row in rows:
        if row["kind"] in ("start", "hold_start"):
            assert row["id"] not in started; started[row["id"]] = row
        elif row["kind"] in ("finish", "hold_finished"):
            assert row["id"] in started and row["id"] not in finished
            finished[row["id"]] = row
            if row["kind"] == "finish":
                assert row["argv"] == started[row["id"]]["argv"]
                if row["exit_code"] == 0:
                    value = json.loads(row["stdout"])
                    if value["command"] in ("consume", "exact", "warm"):
                        assert value["source_host_access_attempts"] == 0
                        for sample in value["samples"]:
                            access = sample["lookup"]["sql_access"]
                            assert not access["denied"] and "edges" not in access["reads"]
                            assert set(access["writes"]) <= {"leases"}
                            checks += 1
    assert started.keys() == finished.keys()
    checks += len(finished)
    return finished


summary = load(HERE / "results/summary.json")
assert summary["qualification"] == "NATIVE_FILEGROUP_SLICE_PASS_M0_INCOMPLETE"
manifests = []
for host, version in (("windows", "v3"), ("wsl", "v1")):
    folder = HERE / f"results/{host}-check-{version}"
    correct = load(folder / "correctness.json")
    assert correct["status"] == "pass" and len(correct["checks"]) == 21
    snapshots(folder, correct["metadata"], current="--require-current-source" in sys.argv); commands(folder)
    folder = HERE / f"results/{host}-bench-v1"
    raw = load(folder / "benchmark.json")
    assert raw["status"] == "pass"
    assert raw["binary_sha256"] == correct["metadata"]["binary_sha256"]
    assert raw["oracle_sha256"] == correct["metadata"]["oracle_sha256"]
    assert raw["correctness_sha256"] == sha(HERE / f"results/{host}-check-{version}/correctness.json")
    snapshots(folder, raw, current="--require-current-source" in sys.argv); receipts = commands(folder)
    manifest = load(folder / "input-manifest.json"); manifests.append(manifest)
    assert len(manifest) == 1002 and sha(folder / "input-manifest.json") == raw["input_manifest_sha256"]
    assert len(raw["full_cycles"]) == 10 and len(raw["fresh_exact"]) == 50
    assert len(raw["warm_exact"]["value"]["samples"]) == 50
    oracle = load(folder / "oracle.json"); assert oracle["exit_code"] == 0
    for run in raw["full_cycles"]:
        producer, consumer = run["producer"], run["consumer"]
        assert consumer["value"]["result"]["provider"] == oracle["providers"]["bundle"]
        assert consumer["value"]["result"]["digests"] == {k: v for k, v in manifest.items() if k.startswith("inputs/")}
        assert consumer["value"]["result"]["materialized_files"] == 2000
        for key in ("process_wall_ns", "os_process_cpu_ns", "observer_cpu_ns", "observer_handshake_ns", "observable_completion_ns"):
            assert run["combined"][key] == producer[key] + consumer[key]
        for row in (producer, consumer):
            assert {k: v for k, v in row.items() if k != "value"} == {k: v for k, v in receipts[row["id"]].items() if k != "utc"}
            assert row["value"] == json.loads(row["stdout"])
        checks += 1
    for row in raw["fresh_exact"] + [raw["warm_exact"]]:
        assert row["value"] == json.loads(row["stdout"])
        assert row["value"]["record_reads"] == len(row["value"]["samples"])
        assert row["stdout"] == receipts[row["id"]]["stdout"]
        checks += 1
    assert summary["hosts"][host] == summarize(host)
assert manifests[0] == manifests[1]

for version in ("v1", "v2"):
    folder = HERE / f"results/windows-check-{version}"
    snapshots(folder, load(folder / "inputs.json"))

for path in [HERE / name for name in ("REPORT.md", "CLOSURE.md", "REPLAY.md", "PROTOCOL.md")]:
    for target in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding="utf-8")):
        if not target.startswith(("http:", "https:", "#")):
            assert (path.parent / target.split("#", 1)[0]).exists(), (path, target)
            checks += 1

print(json.dumps({"status": "native_evidence_verified", "checks": checks, "correctness_groups": 42,
                  "full_cycles": 20, "exact_samples": 200, "m0": "incomplete"}))
