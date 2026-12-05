"""Build comparison-only Rust delivery helper under the same normal O3 flags."""
import argparse,json,os,subprocess,sys,shutil,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument("--copy-to",required=True);a=p.parse_args()
env=os.environ.copy();env["RUSTFLAGS"]="-C target-cpu=native";env["CFLAGS"]="/O2 /Ob3 /arch:AVX2" if os.name=="nt" else "-O3 -march=native -mtune=native"
argv=["cargo","rustc","--locked","--profile","perf","--manifest-path","research/native/Cargo.toml","--bin","pbe-materialize","--","-A","dead_code"]
print(json.dumps({"argv":argv,"environment_override":{k:env[k] for k in ("RUSTFLAGS","CFLAGS")}}),flush=True)
subprocess.run(argv,cwd=ROOT,env=env,check=True)
source=Path(env.get("CARGO_TARGET_DIR",str(ROOT/"research/native/target")))/"perf"/("pbe-materialize.exe" if os.name=="nt" else "pbe-materialize")
dest=Path(a.copy_to).resolve();assert not dest.exists();dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
print(json.dumps({"binary":str(dest),"sha256":hashlib.sha256(dest.read_bytes()).hexdigest()}))
