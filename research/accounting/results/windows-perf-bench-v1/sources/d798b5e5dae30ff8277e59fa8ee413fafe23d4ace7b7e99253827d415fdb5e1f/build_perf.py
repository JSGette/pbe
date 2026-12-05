"""Reproducible host-tuned O3/LTO build; invoke under the campaign command logger."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser();parser.add_argument("--test",action="store_true");args=parser.parse_args()
env=os.environ.copy()
env["RUSTFLAGS"]="-C target-cpu=native"
env["CFLAGS"]="/O2 /Ob3 /arch:AVX2" if os.name=="nt" else "-O3 -march=native -mtune=native"
# Root-cause workaround: rustc1.94 Linux ICE in dead_code diagnostic renderer.
leaf=[] if os.name=="nt" else ["--","-A","dead_code"]
argv=["cargo","test" if args.test else "rustc","--locked","--profile","perf","--manifest-path","research/native/Cargo.toml","--bin","pbe-slice"]
if not args.test:argv+=leaf
print(json.dumps({"command":argv,"environment_override":{k:env[k] for k in ("RUSTFLAGS","CFLAGS")},"scope":"host CPU; Rust fatLTO, C optimized independently; no cross-language LTO"}),flush=True)
subprocess.run(["rustc","--version","--verbose"],cwd=ROOT,env=env,check=True)
subprocess.run(["rustc","--print","cfg","-C","target-cpu=native"],cwd=ROOT,env=env,check=True)
sys.exit(subprocess.run(argv,cwd=ROOT,env=env).returncode)
