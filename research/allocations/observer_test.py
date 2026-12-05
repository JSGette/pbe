"""Regression: error output larger than pipe capacity must not deadlock ACK."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"research/slice"))
from measure import Runner
sys.path.insert(0,str(ROOT/"research"))
from accounting.run import Concurrent

p=argparse.ArgumentParser();p.add_argument("--output",required=True);a=p.parse_args()
out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
row=Runner(sys.executable,out).call(["-c","import sys; sys.stderr.write('E'*131072); sys.stderr.flush(); sys.exit(1)"],expect=1)
assert row["stderr"]=="E"*131072 and row["process_wall_ns"]<15_000_000_000
concurrent=Concurrent(Runner(sys.executable,out))
try:
    entry=concurrent.start(["-c",'import sys,json; print(json.dumps({"event":"decoded_held","budget":{"used":1}}),flush=True); sys.stdin.readline(); print(json.dumps({"padding":"X"*131072}),flush=True)'],held=True)
    concurrent.resume(entry);value=concurrent.finish(entry);assert value["padding"]=="X"*131072
    partial=concurrent.start(["-c",'import sys,json,time; print(json.dumps({"event":"decoded_held","budget":{"used":1}}),flush=True); sys.stdin.readline(); sys.stdout.write("{\\\"unfinished\\\":"); sys.stdout.flush(); sys.stderr.write("partial_ready"); sys.stderr.flush(); time.sleep(60)'],held=True)
    concurrent.resume(partial);deadline=time.monotonic()+10
    error=out/(partial[1]+".stderr.txt")
    while error.read_bytes()!=b"partial_ready":
        assert time.monotonic()<deadline;time.sleep(.01)
    assert concurrent.finish(partial,kill=True) is None
    assert (out/(partial[1]+".stdout.txt")).read_bytes()==b'{"unfinished":'
finally:concurrent.cleanup()
print(json.dumps({"status":"pass","stderr_bytes":len(row["stderr"]),"held_stdout_bytes":len(value["padding"]),"killed_partial_receipt_preserved":True,"wall_ns":row["process_wall_ns"]}))
