"""Deterministic descriptive statistics from retained native receipts."""
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent


def describe(values, divisor=1_000_000):
    values = sorted(x / divisor for x in values)
    return {"n": len(values), "min": values[0], "p50": statistics.median(values),
            "p95": values[math.ceil(0.95 * len(values)) - 1], "max": values[-1]}


def summarize(host):
    raw = json.loads((HERE / f"results/{host}-bench-v1/benchmark.json").read_text(encoding="utf-8"))
    cycles = raw["full_cycles"]; fresh = raw["fresh_exact"]; warm = raw["warm_exact"]["value"]["samples"]
    metrics = {}
    for key in ("process_wall_ns", "os_process_cpu_ns", "observer_cpu_ns", "observer_handshake_ns", "observable_completion_ns"):
        metrics["full_" + key.removesuffix("_ns") + "_ms"] = describe([c["combined"][key] for c in cycles])
    metrics["peak_native_MiB"] = describe([c["combined"]["max_sequential_process_peak_rss_bytes"] for c in cycles], 2**20)
    metrics["store_MiB"] = describe([c["store_file_bytes"] for c in cycles], 2**20)
    for role in ("producer", "consumer"):
        for key in ("process_wall_ns", "os_process_cpu_ns"):
            metrics[role + "_" + key.removesuffix("_ns") + "_ms"] = describe([c[role][key] for c in cycles])
        metrics[role + "_open_ms"] = describe([c[role]["value"]["open_ns"] for c in cycles])
    for key in ("starlark_ns", "producer_ns"):
        metrics[key.removesuffix("_ns") + "_ms"] = describe([c["producer"]["value"][key] for c in cycles])
    for key in ("hydration_ns", "materialization_ns"):
        metrics[key.removesuffix("_ns") + "_ms"] = describe([c["consumer"]["value"]["result"][key] for c in cycles])
    for key in ("process_wall_ns", "os_process_cpu_ns"):
        metrics["fresh_exact_" + key.removesuffix("_ns") + "_ms"] = describe([c[key] for c in fresh])
    metrics["fresh_exact_open_ms"] = describe([c["value"]["open_ns"] for c in fresh])
    for label, samples in (("fresh", [c["value"]["samples"][0] for c in fresh]), ("warm", warm)):
        for key in ("lookup_ns", "integrity_ns"):
            metrics[f"{label}_exact_{key.removesuffix('_ns')}_ms"] = describe([s["lookup"][key] for s in samples])
        metrics[f"{label}_exact_release_ms"] = describe([s["release_ns"] for s in samples])
    return {"platform": raw["platform"], "binary_sha256": raw["binary_sha256"], "metrics": metrics,
            "record_census": raw["record_census"], "counts": cycles[0]["producer"]["value"]["counts"],
            "source_files": 1000, "source_bytes": 256000, "materialized_files": 2000,
            "correctness_groups": 21, "measurement_scope": raw["measurement_scope"]}


if __name__ == "__main__":
    result = {"qualification": "NATIVE_FILEGROUP_SLICE_PASS_M0_INCOMPLETE", "quantiles": "median and nearest-rank empirical p95; n=10 p95 is maximum; no confidence or population-tail claim", "hosts": {host: summarize(host) for host in ("windows", "wsl")}}
    (HERE / "results/summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    for host, data in result["hosts"].items():
        print(host, json.dumps(data["metrics"], indent=2))
