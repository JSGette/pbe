"""Each case is a fresh worker, with preserved output and independently sampled RSS."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time
import traceback

import experiments as e
import integration as i
from run_logged import run,note

CASES={f"P{n:02}":getattr(e,f"p{n:02}") for n in range(9)}
CASES.update({f"P{n:02}":getattr(i,f"p{n:02}") for n in (9,10,11,12,15,16)})
CASES["P13"]=lambda s,c:i.native_case(s,c,"pool")
CASES["P14"]=lambda s,c:i.native_case(s,c,"codec")


def worker(args):
    import psutil
    config=json.loads(Path(args.config).read_text());result_dir=Path(args.output).resolve()
    scratch=Path(args.scratch).resolve()/args.worker;scratch.mkdir(parents=True,exist_ok=False)
    stop=threading.Event();peak=0;child_peak=0;observations=0
    proc=psutil.Process()
    def sample():
        nonlocal peak,child_peak,observations
        while not stop.is_set():
            try:
                peak=max(peak,proc.memory_info().rss)
                child_peak=max(child_peak,sum(c.memory_info().rss for c in proc.children(recursive=True) if c.is_running()))
                observations+=1
            except psutil.Error:pass
            stop.wait(.01)
    sampler=threading.Thread(target=sample,daemon=True);sampler.start()
    result={"case":args.worker,"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "platform":platform.platform(),"python":sys.version,"pid":os.getpid(),
        "protocol_sha256":hashlib.sha256((e.ROOT/"research/PROTOCOL.md").read_bytes()).hexdigest(),
        "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(e.__file__),Path(i.__file__),Path(__file__),e.ROOT/"research/poc/primitives.py")},
        "m0_gate":"not_qualified"}
    start=time.perf_counter_ns();cpu=time.process_time_ns()
    try:
        result["data"]=CASES[args.worker](scratch,config);result["status"]="diagnostic_pass"
    except Exception:
        result["status"]="diagnostic_fail";result["error"]=traceback.format_exc()
    finally:
        stop.set();sampler.join()
        result["worker_wall_ns"]=time.perf_counter_ns()-start;result["worker_cpu_ns"]=time.process_time_ns()-cpu
        result["memory"]={"sampled_worker_rss_peak":peak,"sampled_children_sum_rss_peak":child_peak,"samples":observations,"interval_ms":10,"is_lower_bound":True}
        if os.name!="nt":
            import resource
            result["memory"]["worker_os_peak_rss_bytes"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
            result["child_cpu_seconds"]=resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime+resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime
        else:result["memory"]["worker_os_peak_working_set_bytes"]=getattr(proc.memory_info(),"peak_wset",None)
        # Preserve text from oracle runs independently of ignored scratch trees.
        artifacts=result_dir/(args.worker+"-artifacts");artifacts.mkdir(exist_ok=True)
        for pattern in ("*.stdout","*.stderr","closure.txt"):
            for path in scratch.glob(pattern):(artifacts/path.name).write_bytes(path.read_bytes())
        result_dir.mkdir(parents=True,exist_ok=True)
        with (result_dir/(args.worker+".json")).open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:result[k] for k in ("case","status","worker_wall_ns","memory")},ensure_ascii=False))
    if "error" in result:print(result["error"])
    return 0 if result["status"]=="diagnostic_pass" else 1


def main():
    sys.stdout.reconfigure(encoding="utf-8",errors="backslashreplace")
    parser=argparse.ArgumentParser();parser.add_argument("--config",required=True);parser.add_argument("--output",required=True)
    parser.add_argument("--scratch",required=True);parser.add_argument("--worker");parser.add_argument("--cases",default=",".join(sorted(CASES)))
    args=parser.parse_args()
    if args.worker:return worker(args)
    output=Path(args.output);output.mkdir(parents=True,exist_ok=True)
    failures=[]
    for case in args.cases.split(","):
        code=run([sys.executable,str(Path(__file__).resolve()),"--config",args.config,"--output",args.output,"--scratch",args.scratch,"--worker",case],timeout=600,action="diagnostic-"+case)
        if code:failures.append(case)
    print(json.dumps({"failed":failures,"output":str(output)}))
    return bool(failures)

if __name__=="__main__":sys.exit(main())
