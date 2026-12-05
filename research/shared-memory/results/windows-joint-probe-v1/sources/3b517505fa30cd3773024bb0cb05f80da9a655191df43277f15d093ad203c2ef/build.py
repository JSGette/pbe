"""Same host-tuned flags as accounting; optional allocator observer feature."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument("--test",action="store_true");p.add_argument("--probe",action="store_true")
p.add_argument("--copy-to");a=p.parse_args()
env=os.environ.copy();env["RUSTFLAGS"]="-C target-cpu=native"
env["CFLAGS"]="/O2 /Ob3 /arch:AVX2" if os.name=="nt" else "-O3 -march=native -mtune=native"
argv=["cargo","test" if a.test else "rustc","--locked","--profile","perf","--manifest-path","research/native/Cargo.toml","--bin","pbe-slice"]
if a.probe:argv += ["--features","allocation-probe"]
if not a.test and os.name!="nt":argv += ["--","-A","dead_code"]
print(json.dumps({"command":argv,"environment_override":{k:env[k] for k in ("RUSTFLAGS","CFLAGS")},"target_dir":env.get("CARGO_TARGET_DIR"),"instrumented":a.probe}),flush=True)
subprocess.run(["rustc","--version","--verbose"],cwd=ROOT,env=env,check=True)
subprocess.run(argv,cwd=ROOT,env=env,check=True)
if a.copy_to:
    import hashlib
    target=Path(env.get("CARGO_TARGET_DIR",str(ROOT/"research/native/target")))
    source=target/"perf"/("pbe-slice.exe" if os.name=="nt" else "pbe-slice")
    dest=Path(a.copy_to).resolve();dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():raise RuntimeError("immutable binary destination exists")
    import shutil
    shutil.copy2(source,dest)
    print(json.dumps({"binary":str(dest),"sha256":hashlib.sha256(dest.read_bytes()).hexdigest()}))
