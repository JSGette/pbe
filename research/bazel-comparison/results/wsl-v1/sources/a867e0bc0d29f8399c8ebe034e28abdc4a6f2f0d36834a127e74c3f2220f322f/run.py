"""Matched filegroup-delivery pipelines with sampled owned-process memory."""
import argparse,datetime,json,os,shutil,subprocess,sys,threading,time,traceback,uuid
from pathlib import Path
import psutil
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research/slice"));sys.path.insert(0,str(ROOT/"research"))
from measure import sha,quarantine
from check import source_snapshot
from allocations.run import workload
from accounting.run import outputs

def write(path,value):path.write_text(json.dumps(value,indent=2),encoding="utf-8",newline="\n")
def log(out,row):
    with (out/"commands.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps({"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),**row})+"\n");f.flush();os.fsync(f.fileno())
def snapshot(out):
    result=source_snapshot(out)
    for path in (HERE/"run.py",HERE/"PROTOCOL.md",HERE/"build.py",ROOT/"research/native/src/bin/pbe-materialize.rs",ROOT/"research/allocations/run.py"):
        digest=sha(path);dest=out/"sources"/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());result[path.relative_to(ROOT).as_posix()]=digest
    return result

class Group:
    def __init__(self,out,tag,server=None):
        self.out=out;self.tag=tag;self.server=server;self.roots=[];self.known={};self.lock=threading.Lock();self.stop=threading.Event()
        self.errors=[];self.peak=0;self.samples=0;self.processes={};self.stages=[]
        self.trace=out/(tag+".memory.jsonl");self.file=self.trace.open("w",encoding="utf-8",newline="\n")
        if server:self.add(server,"resident-server")
        self.before=psutil.Process(server).memory_info().rss if server else 0
        self.started=time.perf_counter_ns();self.observer=time.process_time_ns()
        self.thread=threading.Thread(target=self.monitor,daemon=True);self.thread.start()
    def add(self,pid,role):
        try:
            process=psutil.Process(pid);created=process.create_time()
            with self.lock:self.roots.append((pid,created,role))
        except psutil.NoSuchProcess:pass
    def sample(self):
        with self.lock:roots=list(self.roots)
        for pid,created,role in roots:
            try:
                process=psutil.Process(pid)
                if process.create_time()!=created:continue
                self.known[(pid,created)]=(process,role)
                for child in process.children(recursive=True):self.known.setdefault((child.pid,child.create_time()),(child,"descendant"))
            except psutil.NoSuchProcess:pass
        members=[]
        for (pid,created),(process,role) in list(self.known.items()):
            try:
                if not process.is_running() or process.create_time()!=created or process.status()==psutil.STATUS_ZOMBIE:continue
                rss=process.memory_info().rss;name=process.name()
                members.append({"pid":pid,"created":created,"role":role,"name":name,"rss":rss})
                self.processes[str(pid)]={"created":created,"role":role,"name":name}
            except psutil.NoSuchProcess:pass
        total=sum(p["rss"] for p in members);self.peak=max(self.peak,total);self.samples+=1
        self.file.write(json.dumps({"elapsed_ns":time.perf_counter_ns()-self.started,"rss_sum":total,"members":members})+"\n")
    def monitor(self):
        while not self.stop.is_set():
            try:self.sample()
            except Exception as error:self.errors.append(repr(error));return
            self.stop.wait(.01)
    def call(self,name,argv,cwd,expect=0):
        argv=list(map(str,argv));ident=self.tag+"-"+name
        stdout=self.out/(ident+".stdout.txt");stderr=self.out/(ident+".stderr.txt")
        log(self.out,{"kind":"start","id":ident,"argv":argv,"cwd":str(cwd),"expected_exit":expect})
        start=time.perf_counter_ns()
        with stdout.open("wb") as fo,stderr.open("wb") as fe:
            process=subprocess.Popen(argv,cwd=cwd,stdin=subprocess.DEVNULL,stdout=fo,stderr=fe)
            self.add(process.pid,"stage-"+name)
            try:code=process.wait(timeout=180)
            except subprocess.TimeoutExpired:process.kill();process.wait();raise
        wall=time.perf_counter_ns()-start
        row={"kind":"finish","id":ident,"argv":argv,"exit_code":code,"wall_ns":wall,"stdout":stdout.name,"stderr":stderr.name,"stdout_sha256":sha(stdout),"stderr_sha256":sha(stderr)}
        log(self.out,row);self.stages.append(row)
        assert code==expect,(argv,code,stderr.read_text(errors="replace")[-4000:])
        return stdout.read_text(encoding="utf-8",errors="replace")
    def finish(self):
        ended=time.perf_counter_ns();observer=time.process_time_ns()-self.observer
        self.stop.set();self.thread.join(timeout=10);assert not self.thread.is_alive()
        self.sample();self.file.close();assert not self.errors,self.errors
        after=psutil.Process(self.server).memory_info().rss if self.server and psutil.pid_exists(self.server) else 0
        return {"tag":self.tag,"wall_ns":ended-self.started,"observer_cpu_ns":observer,"sampled_peak_rss_sum":self.peak,
                "sample_count":self.samples,"sampling_period_ms":10,"server_rss_before":self.before,"server_rss_after":after,
                "processes":self.processes,"stages":self.stages,"trace":self.trace.name,"trace_sha256":sha(self.trace)}

def request(out,tag,operation,server=None):
    group=Group(out,tag,server)
    try:value=operation(group)
    finally:result=group.finish()
    result["value"]=value;log(out,{"kind":"request_finished",**result});return result

def startup(args,scratch,base,batch=False):
    return [args.bazel,"--ignore_all_rc_files","--output_user_root="+str(scratch/"bazel-install"),"--output_base="+str(base)]+(["--batch"] if batch else [])
def build(args,scratch,base,batch=False):
    return startup(args,scratch,base,batch)+["build","//:bundle","--aspects=//:slice_oracle.bzl%export","--output_groups=slice_oracle","--incompatible_filegroup_runfiles_for_data=true","--incompatible_always_include_files_in_data=true","--lockfile_mode=off","--noshow_progress","--color=no","--curses=no","--remote_cache=","--disk_cache="]
def materialize(args,scratch,dest,hashes=None):
    return [args.materializer,"--workspace",scratch/"bazel-workspace","--provider",scratch/"bazel-workspace/bazel-bin/bundle.slice-oracle.json","--hashes",hashes or scratch/"input-manifest.json","--out",dest]
def consume(args,db,context,dest):
    return [args.exe,"consume-bounded","--db",db,"--context",context,"--label","//:bundle","--out",dest,"--memory-budget",8388608,"--cache-bytes",131072,"--project-records"]
def pbe_value(value):
    a=value["result"]["accounting"];assert a["project_records"] and not a["allocation_probe_enabled"]
    assert a["after_drop"]["used"]==0 and a["budget"]["peak"]<=8388608 and value["source_host_access_attempts"]==0
    assert value["result"]["materialized_files"]==2000

def prepare(args,scratch,out):
    scratch.mkdir(parents=True,exist_ok=False);out.mkdir(parents=True,exist_ok=False)
    correct=json.loads(Path(args.correctness).read_text());assert correct["status"]=="pass" and not correct["probe"] and correct["binary_sha256"]==sha(args.exe)
    for name,digest in correct["source_sha256"].items():assert sha(ROOT/name.replace("\\","/"))==digest,name
    metadata={"source_sha256":snapshot(out),"binary_sha256":{k:sha(getattr(args,k)) for k in ("exe","bazel","materializer")},"correctness_sha256":sha(args.correctness)}
    write(out/"inputs.json",metadata)
    template=scratch/"template";manifest=workload(template,10);write(scratch/"input-manifest.json",manifest);write(out/"input-manifest.json",manifest)
    for name in ["bazel-workspace","warm-pbe-workspace"]+[f"cold-pbe-{i}" for i in range(10)]:shutil.copytree(template,scratch/name)
    shutil.copyfile(ROOT/"research/slice/oracle.bzl",scratch/"bazel-workspace/slice_oracle.bzl")
    bazel_dir=scratch/"bazel-workspace"
    preflight=request(out,"preflight-bazel",lambda g:(g.call("build",build(args,scratch,scratch/"preflight-base",True),bazel_dir),g.call("materialize",materialize(args,scratch,scratch/"preflight-bazel-out"),ROOT)))
    assert any("java" in p["name"].lower() for p in preflight["processes"].values()),preflight["processes"]
    provider=json.loads((bazel_dir/"bazel-bin/bundle.slice-oracle.json").read_text());write(out/"provider.json",provider)
    hashes={k:v for k,v in manifest.items() if k.startswith("inputs/")};outputs(scratch/"preflight-bazel-out",provider,hashes)
    def prep_pbe(g):
        sealed=json.loads(g.call("produce",[args.exe,"produce","--db",scratch/"warm.db","--workspace",scratch/"warm-pbe-workspace","--targets","bundle"],ROOT))
        quarantine(scratch/"warm-pbe-workspace",scratch,lambda r:log(out,r))
        value=json.loads(g.call("consume",consume(args,scratch/"warm.db",sealed["context"],scratch/"preflight-pbe-out"),ROOT));pbe_value(value)
        return {"context":sealed["context"],"consume":value}
    pbe=request(out,"preflight-pbe",prep_pbe);outputs(scratch/"preflight-pbe-out",provider,hashes)
    wrong=dict(manifest);wrong[next(k for k in wrong if k.startswith("inputs/"))]="0"*64;write(scratch/"wrong-hashes.json",wrong)
    rejection=request(out,"preflight-materializer-error",lambda g:g.call("bad-hash",materialize(args,scratch,scratch/"wrong-out",scratch/"wrong-hashes.json"),ROOT,expect=1))
    assert "source digest mismatch" in (out/rejection["stages"][0]["stderr"]).read_text()
    result={"status":"pass",**metadata,"context":pbe["value"]["context"],"preflight_bazel":preflight,"preflight_pbe":pbe,"materializer_error":rejection,"manifest_sha256":sha(out/"input-manifest.json"),"provider_sha256":sha(out/"provider.json")}
    write(out/"prepared.json",result);print(json.dumps({"status":"prepared","output":str(out)}),flush=True)

def measure(args,scratch,out):
    prep=json.loads((out/"prepared.json").read_text());assert prep["status"]=="pass" and not (out/"comparison.json").exists()
    for name,digest in prep["source_sha256"].items():assert sha(ROOT/name.replace("\\","/"))==digest,name
    for name,digest in prep["binary_sha256"].items():assert sha(getattr(args,name))==digest,name
    provider=json.loads((out/"provider.json").read_text());hashes={k:v for k,v in json.loads((out/"input-manifest.json").read_text()).items() if k.startswith("inputs/")}
    cases={};server=None;server_started=False;warm_base=scratch/"warm-base";bazel_dir=scratch/"bazel-workspace"
    try:
        for scenario in ("cold","warm"):
            if scenario=="warm":
                server_started=True
                request(out,"warm-server-start",lambda g:g.call("build",build(args,scratch,warm_base),bazel_dir))
                info=request(out,"warm-server-pid",lambda g:g.call("info",startup(args,scratch,warm_base)+["info","server_pid"],bazel_dir))
                server=int(info["value"].strip());process=psutil.Process(server)
                assert "java" in process.name().lower(),process.name()
                log(out,{"kind":"owned_server_discovered","pid":server,"created":process.create_time(),"output_base":str(warm_base)})
            pairs=[]
            for index in range(10):
                pair={"index":index,"order":["pbe","bazel"] if index%2==0 else ["bazel","pbe"]}
                for engine in pair["order"]:
                    tag=f"{scenario}-{index}-{engine}";dest=scratch/(tag+"-out")
                    if engine=="pbe":
                        def operation(g):
                            db=scratch/"warm.db";context=prep["context"]
                            if scenario=="cold":
                                db=scratch/f"cold-{index}.db";assert not db.exists()
                                sealed=json.loads(g.call("produce",[args.exe,"produce","--db",db,"--workspace",scratch/f"cold-pbe-{index}","--targets","bundle"],ROOT));context=sealed["context"]
                                quarantine(scratch/f"cold-pbe-{index}",scratch,lambda r:log(out,r))
                            value=json.loads(g.call("consume",consume(args,db,context,dest),ROOT));pbe_value(value);return value
                        row=request(out,tag,operation)
                    else:
                        def operation(g):
                            base=warm_base if scenario=="warm" else scratch/f"cold-base-{index}"
                            if scenario=="cold":assert not base.exists()
                            g.call("build",build(args,scratch,base,scenario=="cold"),bazel_dir)
                            return json.loads(g.call("materialize",materialize(args,scratch,dest),ROOT))
                        row=request(out,tag,operation,server if scenario=="warm" else None)
                        assert row["value"]["materialized_files"]==2000
                        assert any("java" in p["name"].lower() for p in row["processes"].values())
                    assert row["sampled_peak_rss_sum"]>0;outputs(dest,provider,hashes);pair[engine]=row
                pairs.append(pair);write(out/(scenario+"-partial.json"),pairs)
                print(json.dumps({"scenario":scenario,"pair":index+1,"status":"pass"}),flush=True)
            cases[scenario]=pairs
    finally:
        if server_started:
            shutdown=request(out,"warm-server-shutdown",lambda g:g.call("shutdown",startup(args,scratch,warm_base)+["shutdown"],bazel_dir))
            deadline=time.monotonic()+10
            while server is not None and psutil.pid_exists(server) and time.monotonic()<deadline:
                if psutil.Process(server).status()==psutil.STATUS_ZOMBIE:break
                time.sleep(.05)
            alive=server is not None and psutil.pid_exists(server) and psutil.Process(server).status()!=psutil.STATUS_ZOMBIE
            log(out,{"kind":"owned_server_shutdown","pid":server,"still_alive":alive});assert not alive
    write(out/"comparison.json",{"status":"pass","prepared_sha256":sha(out/"prepared.json"),"cases":cases,"sample_period_ms":10,"scope":"filegroup provider export and private synced file delivery; no compiled actions; sampled aggregate RSS"})
    print(json.dumps({"status":"pass","pairs":20,"output":str(out)}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["prepare","measure"])
    for name in ("exe","bazel","materializer","scratch","output"):p.add_argument("--"+name,required=True)
    p.add_argument("--correctness");args=p.parse_args()
    for name in ("exe","bazel","materializer"):setattr(args,name,str(Path(getattr(args,name)).resolve()))
    try:(prepare if args.phase=="prepare" else measure)(args,Path(args.scratch).resolve(),Path(args.output).resolve())
    except Exception:
        Path(args.output).mkdir(parents=True,exist_ok=True);(Path(args.output)/(args.phase+"-failure.txt")).write_text(traceback.format_exc(),encoding="utf-8");raise
