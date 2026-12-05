"""Capture immutable normal/probe builds and probe unit tests for joint admission."""
import argparse,json,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"))
from check import source_snapshot
from measure import sha
p=argparse.ArgumentParser();p.add_argument("--output",required=True);p.add_argument("--bin-dir",required=True);a=p.parse_args()
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False);bins=Path(a.bin_dir).resolve();bins.mkdir(parents=True,exist_ok=False)
data={"source_sha256":source_snapshot(out),"commands":[],"binaries":{}}
for path in (HERE/"prepare.py",HERE/"PROTOCOL.md",ROOT/"research/allocations/build.py"):
    digest=sha(path);dest=out/"sources"/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());data["source_sha256"][path.relative_to(ROOT).as_posix()]=digest
for name,opts in (("probe-unit",["--test","--probe"]),("normal",[]),("probe",["--probe"])):
    dest=bins/(name+(".exe" if sys.platform=="win32" else ""));argv=[sys.executable,str(ROOT/"research/allocations/build.py"),*opts]
    if name!="probe-unit":argv += ["--copy-to",str(dest)]
    r=subprocess.run(argv,cwd=ROOT,capture_output=True)
    for stream,value in (("stdout",r.stdout),("stderr",r.stderr)):(out/f"{name}.{stream}.txt").write_bytes(value)
    data["commands"].append({"name":name,"argv":argv,"exit_code":r.returncode,**{s+"_sha256":sha(out/f"{name}.{s}.txt") for s in ("stdout","stderr")}})
    (out/"build.json").write_text(json.dumps(data,indent=2),encoding="utf-8",newline="\n");r.check_returncode()
    if name=="probe-unit":assert b"test result: ok. 17 passed" in r.stdout
    else:data["binaries"][name]={"path":str(dest),"sha256":sha(dest)}
    print(json.dumps({"step":name,"status":"pass"}),flush=True)
data["status"]="pass";(out/"build.json").write_text(json.dumps(data,indent=2),encoding="utf-8",newline="\n")
