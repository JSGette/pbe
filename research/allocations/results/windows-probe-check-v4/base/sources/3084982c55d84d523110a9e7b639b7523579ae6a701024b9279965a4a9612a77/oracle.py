"""Export real Bazel DefaultInfo, never a handwritten expected provider."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time

HERE=Path(__file__).resolve().parent
def run_oracle(workspace,bazel,output_root,targets):
    shutil.copyfile(HERE/"oracle.bzl",workspace/"slice_oracle.bzl")
    args=[str(bazel),"--ignore_all_rc_files","--output_user_root="+str(output_root),"--batch","build"]
    args += ["//:"+t for t in targets]
    args += ["--aspects=//:slice_oracle.bzl%export","--output_groups=slice_oracle","--incompatible_filegroup_runfiles_for_data=true","--incompatible_always_include_files_in_data=true","--lockfile_mode=off","--noshow_progress","--color=no","--curses=no","--remote_cache=","--disk_cache="]
    start=time.perf_counter_ns();cp=subprocess.run(args,cwd=workspace,capture_output=True,timeout=180)
    result={"argv":args,"wall_ns":time.perf_counter_ns()-start,"exit_code":cp.returncode,
            "stdout":cp.stdout.decode(errors="replace"),"stderr":cp.stderr.decode(errors="replace")}
    if cp.returncode:return result
    result["providers"]={t:json.loads((workspace/"bazel-bin"/(t+".slice-oracle.json")).read_text(encoding="utf-8")) for t in targets}
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--bazel",required=True);p.add_argument("--scratch",required=True);p.add_argument("--output",required=True);args=p.parse_args()
    scratch=Path(args.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
    workspace=scratch/"workspace";shutil.copytree(HERE/"fixture",workspace)
    result=run_oracle(workspace,args.bazel,scratch/"bazel-root",["leaf","single","empty","bundle","as_data"])
    Path(args.output).write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2));raise SystemExit(result["exit_code"])
