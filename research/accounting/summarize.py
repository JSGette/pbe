"""Descriptive paired statistics; no population tail or isolated causal claim."""
import json
import math
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
def stats(values,divisor=1):
    values=sorted(x/divisor for x in values)
    return {"n":len(values),"min":values[0],"p50":statistics.median(values),"p95":values[math.ceil(.95*len(values))-1],"max":values[-1]}

def summarize(host,profile="release"):
    suffix="bench-v1" if profile=="release" else "perf-bench-v1"
    raw=json.loads((HERE/f"results/{host}-{suffix}/benchmark.json").read_text(encoding="utf-8"))
    modes={}
    for mode in ("existing","bounded"):
        rows=[p[mode] for p in raw["pairs"]]
        modes[mode]={label:stats([r[key] for r in rows],scale) for key,label,scale in (
            ("process_wall_ns","wall_ms",1e6),("os_process_cpu_ns","cpu_ms",1e6),("os_peak_rss_bytes_at_completion","peak_MiB",2**20),
            ("observer_cpu_ns","observer_cpu_ms",1e6),("observer_handshake_ns","observer_handshake_ms",1e6))}
    accounts=[p["bounded"]["value"]["result"]["accounting"] for p in raw["pairs"]]
    return {"modes":modes,"paired_wall_ratio_bounded_over_existing":stats([p["bounded"]["process_wall_ns"]/p["existing"]["process_wall_ns"] for p in raw["pairs"]]),
            "admitted_peak_bytes":stats([a["budget"]["peak"] for a in accounts]),
            "cache_resident_bytes_before_drop":stats([a["cache_resident_charge"] for a in accounts]),
            "evictions":stats([a["evictions"] for a in accounts]),"payload_reads":stats([a["payload_reads"] for a in accounts]),
            "census":raw["census"],"binary_sha256":raw["binary_sha256"]}

def compiler_summary(host):
    raw=json.loads((HERE/f"results/{host}-compiler-pairs-v1/comparison.json").read_text(encoding="utf-8"))
    modes={mode:{label:stats([p[mode][key] for p in raw["pairs"]],scale) for key,label,scale in (
        ("process_wall_ns","wall_ms",1e6),("os_process_cpu_ns","cpu_ms",1e6),("os_peak_rss_bytes_at_completion","peak_MiB",2**20))} for mode in ("release","perf")}
    return {"modes":modes,"paired_wall_ratio_perf_over_release":stats([p["perf"]["process_wall_ns"]/p["release"]["process_wall_ns"] for p in raw["pairs"]]),"binary_bytes":raw["binary_bytes"]}

if __name__=="__main__":
    result={"qualification":"EXPLICIT_RECORD_DOMAIN_PASS_M0_INCOMPLETE","quantiles":"median; nearest-rank empirical p95 (maximum for n10)","hosts":{h:summarize(h) for h in ("windows","wsl")}}
    if all((HERE/f"results/{h}-perf-bench-v1/benchmark.json").exists() for h in ("windows","wsl")):
        result["optimized"]={h:summarize(h,"perf") for h in ("windows","wsl")}
    if all((HERE/f"results/{h}-compiler-pairs-v1/comparison.json").exists() for h in ("windows","wsl")):
        result["compiler_comparison"]={h:compiler_summary(h) for h in ("windows","wsl")}
    (HERE/"results/summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    for host,data in result["hosts"].items():print(host,json.dumps({k:v for k,v in data.items() if k not in ("census",)},indent=2))
