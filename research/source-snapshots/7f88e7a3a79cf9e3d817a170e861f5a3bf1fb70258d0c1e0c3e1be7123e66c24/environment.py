import argparse
import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
import psutil

parser=argparse.ArgumentParser();parser.add_argument("--config",required=True);parser.add_argument("--output",required=True);args=parser.parse_args()
config=json.loads(Path(args.config).read_text());root=Path(__file__).resolve().parents[2]
data={"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"platform":platform.platform(),"python":sys.version,
      "machine":platform.machine(),"processor":platform.processor(),"logical_cpus":psutil.cpu_count(),"physical_cores":psutil.cpu_count(logical=False),
      "memory":psutil.virtual_memory()._asdict(),"sqlite":sqlite3.sqlite_version,
      "disk":shutil.disk_usage(root if os.name=="nt" else "/var/tmp")._asdict(),
      "dependencies":sorted((d.metadata["Name"],d.version) for d in importlib.metadata.distributions()),
      "binaries":{key:{"path":path,"sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"bytes":Path(path).stat().st_size} for key,path in config.items()},
      "cache_policy":"fresh process where specified; OS cache uncontrolled; no page-cache drop",
      "dedicated_host":False,"power_policy":"not controlled","antivirus":"not controlled","hardware_comparison":"same host; Windows vs WSL2 guest"}
if os.name!="nt":
    data["cpuinfo_first_block"]=Path("/proc/cpuinfo").read_text().split("\n\n")[0]
    data["kernel"]=subprocess.run(["uname","-a"],capture_output=True,text=True,check=True).stdout.strip()
else:
    data["processor_identifier"]=os.environ.get("PROCESSOR_IDENTIFIER")
    before=time.time_ns();cp=subprocess.run(["wsl","-d","Ubuntu","--","date","+%s%N"],capture_output=True,text=True,check=True);after=time.time_ns()
    other=int(cp.stdout.strip());data["wsl_clock_observation"]={"windows_before_unix_ns":before,"windows_after_unix_ns":after,"wsl_unix_ns":other,
        "midpoint_skew_seconds":(other-(before+after)//2)/1e9,"uncertainty_seconds":(after-before)/2e9}
Path(args.output).write_text(json.dumps(data,indent=2),encoding="utf-8")
print(json.dumps({"platform":data["platform"],"logical_cpus":data["logical_cpus"],"memory_total":data["memory"]["total"],"binaries":data["binaries"],"clock":data.get("wsl_clock_observation")},indent=2))
