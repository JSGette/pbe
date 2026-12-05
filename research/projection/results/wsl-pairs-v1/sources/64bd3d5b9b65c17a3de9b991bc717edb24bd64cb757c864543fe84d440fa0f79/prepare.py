"""Capture normal unit tests and immutable normal/probe O3 executables."""
import argparse,json,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"))
from check import source_snapshot
from measure import sha
p=argparse.ArgumentParser();p.add_argument("--output",required=True);p.add_argument("--bin-dir",required=True);a=p.parse_args()
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
bins=Path(a.bin_dir).resolve();bins.mkdir(parents=True,exist_ok=False)
data={"source_sha256":source_snapshot(out),"build_helper_sha256":sha(ROOT/"research/allocations/build.py"),"commands":[],"binaries":{}}
for name,options in (("normal-unit",["--test"]),("normal",[]),("probe",["--probe"])):
    dest=bins/(name+(".exe" if sys.platform=="win32" else ""))
    argv=[sys.executable,str(ROOT/"research/allocations/build.py"),*options]
    if name!="normal-unit":argv += ["--copy-to",str(dest)]
    r=subprocess.run(argv,cwd=ROOT,capture_output=True)
    (out/(name+".stdout.txt")).write_bytes(r.stdout);(out/(name+".stderr.txt")).write_bytes(r.stderr)
    data["commands"].append({"argv":argv,"exit_code":r.returncode,"stdout_sha256":sha(out/(name+".stdout.txt")),"stderr_sha256":sha(out/(name+".stderr.txt"))})
    (out/"build.json").write_text(json.dumps(data,indent=2));r.check_returncode()
    if name=="normal-unit":assert b"test result: ok. 11 passed" in r.stdout
    else:data["binaries"][name]={"path":str(dest),"sha256":sha(dest)}
    print(json.dumps({"step":name,"status":"pass"}),flush=True)
data["status"]="pass";(out/"build.json").write_text(json.dumps(data,indent=2))
