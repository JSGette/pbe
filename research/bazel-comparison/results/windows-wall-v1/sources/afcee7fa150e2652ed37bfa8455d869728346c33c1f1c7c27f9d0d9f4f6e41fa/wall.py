"""Separate timing requests with no RSS observer or wait polling."""
import argparse,json,shutil,subprocess,threading,time,traceback
from pathlib import Path
import run as base
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def request(out,tag,operation):
    stages=[];base.log(out,{"kind":"request_start","tag":tag})
    def call(name,argv,cwd,expect=0):
        argv=list(map(str,argv));prefix=tag+"-"+name
        stdout=out/(prefix+".stdout.txt");stderr=out/(prefix+".stderr.txt");timed_out=[]
        started=time.perf_counter_ns()
        with stdout.open("wb") as fo,stderr.open("wb") as fe:
            process=subprocess.Popen(argv,cwd=cwd,stdin=subprocess.DEVNULL,stdout=fo,stderr=fe)
            def expired():
                timed_out.append(True)
                try:
                    parent=base.psutil.Process(process.pid)
                    for child in parent.children(recursive=True):
                        try:child.kill()
                        except base.psutil.NoSuchProcess:pass
                    parent.kill()
                except base.psutil.NoSuchProcess:pass
            deadline=threading.Timer(180,expired);deadline.daemon=True;deadline.start()
            try:code=process.wait()
            finally:deadline.cancel();deadline.join()
        wall=time.perf_counter_ns()-started
        row={"id":prefix,"argv":argv,"cwd":str(cwd),"exit_code":code,"expected_exit":expect,"wall_ns":wall,
             "stdout":stdout.name,"stderr":stderr.name,"stdout_sha256":base.sha(stdout),"stderr_sha256":base.sha(stderr),"timed_out":bool(timed_out)}
        stages.append(row)
        assert not timed_out and code==expect,(argv,code,stderr.read_text(errors="replace")[-4000:])
        return stdout.read_text(encoding="utf-8")
    started=time.perf_counter_ns()
    try:value=operation(call)
    finally:
        wall=time.perf_counter_ns()-started
        for stage in stages:base.log(out,{"kind":"stage_finished",**stage})
    row={"tag":tag,"wall_ns":wall,"stages":stages,"value":value}
    base.log(out,{"kind":"request_finished",**row});return row

def run(args):
    prepared=Path(args.prepared).resolve();original=Path(args.original_scratch).resolve()
    out=Path(args.output).resolve();scratch=Path(args.scratch).resolve()
    prep=base.json.loads((prepared/"prepared.json").read_text());assert prep["status"]=="pass"
    for name,digest in prep["source_sha256"].items():assert base.sha(ROOT/name.replace("\\","/"))==digest,name
    for name,digest in prep["binary_sha256"].items():assert base.sha(getattr(args,name))==digest,name
    out.mkdir(parents=True,exist_ok=False);scratch.mkdir(parents=True,exist_ok=False)
    sources=base.snapshot(out)
    for name in ("wall.py","WALL-PROTOCOL.md"):
        path=HERE/name;digest=base.sha(path);dest=out/"sources"/digest/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());sources[path.relative_to(ROOT).as_posix()]=digest
    base.write(out/"inputs.json",{"source_sha256":sources,"binary_sha256":prep["binary_sha256"],"prepared_sha256":base.sha(prepared/"prepared.json")})
    for i in range(10):shutil.copytree(original/"template",scratch/f"cold-workspace-{i}")
    provider=base.json.loads((prepared/"provider.json").read_text());hashes={k:v for k,v in base.json.loads((prepared/"input-manifest.json").read_text()).items() if k.startswith("inputs/")}
    bazel_dir=original/"bazel-workspace";warm_base=scratch/"warm-base";server_started=False;server=None;cases={}
    try:
        for scenario in ("cold","warm"):
            if scenario=="warm":
                server_started=True
                request(out,"server-start",lambda call:call("build",base.build(args,original,warm_base),bazel_dir))
                row=request(out,"server-pid",lambda call:call("info",base.startup(args,original,warm_base)+["info","server_pid"],bazel_dir))
                server=int(row["value"].strip());assert "java" in base.psutil.Process(server).name().lower()
                base.log(out,{"kind":"owned_server_discovered","pid":server,"output_base":str(warm_base)})
            pairs=[]
            for i in range(10):
                pair={"index":i,"order":["pbe","bazel"] if i%2==0 else ["bazel","pbe"]}
                for engine in pair["order"]:
                    tag=f"{scenario}-{i}-{engine}";dest=scratch/(tag+"-out")
                    if engine=="pbe":
                        def operation(call):
                            db=original/"warm.db";context=prep["context"]
                            if scenario=="cold":
                                db=scratch/f"cold-{i}.db";workspace=scratch/f"cold-workspace-{i}";assert not db.exists()
                                sealed=json.loads(call("produce",[args.exe,"produce","--db",db,"--workspace",workspace,"--targets","bundle"],ROOT));context=sealed["context"]
                                base.quarantine(workspace,scratch,lambda r:base.log(out,r))
                            return json.loads(call("consume",base.consume(args,db,context,dest),ROOT))
                    else:
                        def operation(call):
                            output_base=warm_base if scenario=="warm" else scratch/f"cold-base-{i}"
                            if scenario=="cold":assert not output_base.exists()
                            call("build",base.build(args,original,output_base,scenario=="cold"),bazel_dir)
                            return json.loads(call("materialize",base.materialize(args,original,dest),ROOT))
                    row=request(out,tag,operation)
                    if engine=="pbe":base.pbe_value(row["value"])
                    else:assert row["value"]["materialized_files"]==2000
                    base.outputs(dest,provider,hashes);pair[engine]=row
                pairs.append(pair);base.write(out/(scenario+"-partial.json"),pairs);print(json.dumps({"scenario":scenario,"pair":i+1,"status":"pass"}),flush=True)
            cases[scenario]=pairs
    finally:
        if server_started:
            request(out,"server-shutdown",lambda call:call("shutdown",base.startup(args,original,warm_base)+["shutdown"],bazel_dir))
            alive=server is not None and base.psutil.pid_exists(server) and base.psutil.Process(server).status()!=base.psutil.STATUS_ZOMBIE
            base.log(out,{"kind":"owned_server_shutdown","pid":server,"still_alive":alive});assert not alive
    base.write(out/"comparison.json",{"status":"pass","cases":cases,"inputs_sha256":base.sha(out/"inputs.json"),"memory_sampling":False,"wait":"blocking-with-sleeping-deadline"})
    print(json.dumps({"status":"pass","pairs":20,"output":str(out)}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("exe","bazel","materializer","prepared","original-scratch","scratch","output"):p.add_argument("--"+name,required=True)
    args=p.parse_args()
    for name in ("exe","bazel","materializer"):setattr(args,name,str(Path(getattr(args,name)).resolve()))
    try:run(args)
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True);(Path(args.output)/"failure.txt").write_text(traceback.format_exc(),encoding="utf-8");raise
