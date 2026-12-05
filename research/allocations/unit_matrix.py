"""Capture final-source normal/probe unit suites under the same perf flags."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from run import snapshot

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
p=argparse.ArgumentParser();p.add_argument("--output",required=True);a=p.parse_args()
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
result={"source_sha256":snapshot(out),"profiles":{}}
for profile,count in (("normal",7),("probe",11)):
    argv=[sys.executable,str(HERE/"build.py"),"--test"]+(["--probe"] if profile=="probe" else [])
    run=subprocess.run(argv,cwd=ROOT,capture_output=True)
    (out/(profile+".stdout.txt")).write_bytes(run.stdout);(out/(profile+".stderr.txt")).write_bytes(run.stderr)
    result["profiles"][profile]={"argv":argv,"exit_code":run.returncode,"expected_tests":count}
    print(json.dumps({"profile":profile,"exit_code":run.returncode,"tests":count}),flush=True)
    (out/"unit.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    assert run.returncode==0 and f"test result: ok. {count} passed".encode() in run.stdout
result["status"]="pass";(out/"unit.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
