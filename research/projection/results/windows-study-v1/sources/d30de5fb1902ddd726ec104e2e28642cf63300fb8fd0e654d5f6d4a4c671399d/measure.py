"""Black-box native command receipts with OS accounting and explicit observer cost."""
import ctypes
import datetime
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
import uuid
import psutil

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

class Runner:
    def __init__(self,exe,out):
        self.exe=str(Path(exe).resolve());self.out=Path(out);self.out.mkdir(parents=True,exist_ok=True)
    def log(self,record):
        record={"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),**record}
        with (self.out/"commands.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(record,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
    def line(self,p,timeout=60):
        q=queue.Queue();threading.Thread(target=lambda:q.put(p.stdout.readline()),daemon=True).start()
        try:return q.get(timeout=timeout)
        except queue.Empty:p.kill();p.wait();raise TimeoutError("native response deadline")
    def call(self,command,*,expect=0,env=None):
        ident=uuid.uuid4().hex;argv=[self.exe,*map(str,command),"--ack"]
        self.log({"kind":"start","id":ident,"argv":argv,"environment_override":env or {}})
        if os.name!="nt":
            import resource
            old=resource.getrusage(resource.RUSAGE_CHILDREN)
        start=time.perf_counter_ns();observer=time.process_time_ns()
        p=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={**os.environ,**(env or {})})
        # Drain stderr while waiting for the stdout/ACK protocol. A large error
        # receipt can fill a Windows pipe before the child closes stdout.
        error_chunks=[]
        error_reader=threading.Thread(target=lambda:error_chunks.append(p.stderr.read()),daemon=True)
        error_reader.start()
        peak=None;line=self.line(p);ready=time.perf_counter_ns()
        if line:
            process=psutil.Process(p.pid)
            if os.name=="nt":peak=process.memory_info().peak_wset
            else:
                status=Path(f"/proc/{p.pid}/status").read_text()
                peak=int(next(x.split()[1] for x in status.splitlines() if x.startswith("VmHWM:")))*1024
            p.stdin.write(b"\n");p.stdin.flush()
        handed=time.perf_counter_ns();p.stdin.close();code=p.wait(timeout=60)
        remaining=p.stdout.read();error_reader.join(timeout=10)
        assert not error_reader.is_alive(),"stderr drain deadline"
        stderr=b"".join(error_chunks).decode("utf-8",errors="replace")
        wall=time.perf_counter_ns()-start;observer_cpu=time.process_time_ns()-observer
        if os.name=="nt":
            from ctypes.wintypes import FILETIME
            creation,exit_time,kernel,user=FILETIME(),FILETIME(),FILETIME(),FILETIME()
            fn=ctypes.WinDLL("kernel32",use_last_error=True).GetProcessTimes
            fn.argtypes=[ctypes.c_void_p]+[ctypes.POINTER(FILETIME)]*4;fn.restype=ctypes.c_int
            ok=fn(int(p._handle),ctypes.byref(creation),ctypes.byref(exit_time),ctypes.byref(kernel),ctypes.byref(user))
            if not ok:raise ctypes.WinError(ctypes.get_last_error())
            cpu=((kernel.dwHighDateTime<<32)+kernel.dwLowDateTime+(user.dwHighDateTime<<32)+user.dwLowDateTime)*100
        else:
            new=resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu=int(((new.ru_utime-old.ru_utime)+(new.ru_stime-old.ru_stime))*1e9)
        row={"kind":"finish","id":ident,"argv":argv,"exit_code":code,"process_wall_ns":wall,
             "observable_completion_ns":ready-start,"observer_handshake_ns":handed-ready,"observer_cpu_ns":observer_cpu,
             "os_process_cpu_ns":cpu,"os_peak_rss_bytes_at_completion":peak,
             "stdout":(line+remaining).decode("utf-8",errors="replace"),"stderr":stderr}
        self.log(row)
        assert code==expect,(argv,code,stderr)
        row["value"]=json.loads(line) if code==0 else None
        return row
    def hold(self,db,context,label):
        argv=[self.exe,"consume","--db",str(db),"--context",context,"--label",label,"--hold"]
        ident=uuid.uuid4().hex;self.log({"kind":"hold_start","id":ident,"argv":argv})
        p=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        line=self.line(p);assert line,(p.wait(),p.stderr.read())
        receipt=json.loads(line);assert receipt["event"]=="lease_held"
        self.log({"kind":"held","id":ident,"pid":p.pid,"receipt":receipt})
        return p,ident
    def finish_hold(self,held,kill=False):
        p,ident=held
        if kill:p.kill()
        else:p.stdin.write(b"\n");p.stdin.flush()
        p.stdin.close();p.wait(timeout=60);stdout=p.stdout.read().decode();stderr=p.stderr.read().decode(errors="replace")
        self.log({"kind":"hold_finished","id":ident,"killed":kill,"exit_code":p.returncode,"stdout":stdout,"stderr":stderr})
        if not kill:assert p.returncode==0,stderr
        return json.loads(stdout) if stdout else None

def fixture(source,dest):
    import shutil
    shutil.copytree(source,dest)
    return dest

def quarantine(workspace,root,log):
    root=Path(root).resolve();workspace=Path(workspace).resolve();target=workspace.with_name(workspace.name+"-quarantined")
    assert workspace.is_relative_to(root) and target.resolve().is_relative_to(root) and not target.exists()
    log({"kind":"quarantine_source","source":str(workspace),"destination":str(target)})
    workspace.rename(target)
    assert not workspace.exists()
    return target
