"""Real library/oracle integrations and deliberately narrow research models."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import sqlite3
import struct
import subprocess
import sys
import threading
import time

from experiments import ROOT, Store, MerkleMap, canonical, digest, timed, paired


EXPRESSION='[1 + 2, [x*x for x in range(5)], {"b": 2, "a": 1}, None, True, "hello", (1, 2), sorted([3, 1, 2]), "ab".upper(), len({"x": 1})]'


def oracle(scratch,config,edit=False,expression=EXPRESSION,expect_error=False):
    scratch.mkdir(parents=True,exist_ok=True)
    workspace=scratch/"workspace";workspace.mkdir(exist_ok=True)
    (workspace/"MODULE.bazel").write_text('module(name = "pbe_probe")\n',encoding="utf-8")
    (workspace/"defs.bzl").write_text('RESULT = repr('+expression+')\nprint("PBE_ORACLE:" + RESULT)\ndef _impl(ctx):\n    ctx.actions.write(ctx.outputs.out, RESULT + "\\n")\nemit = rule(implementation = _impl, outputs = {"out": "%{name}.txt"})\n',encoding="utf-8")
    (workspace/"BUILD.bazel").write_text('load(":defs.bzl", "emit")\nemit(name = "probe")\nfilegroup(name = "all", srcs = [":probe", "source.txt"])\n',encoding="utf-8")
    (workspace/"source.txt").write_text("source" if not edit else "edited",encoding="utf-8")
    command=[config["bazel"],"--ignore_all_rc_files","--output_user_root="+str(scratch/"bazel-root"),"--batch","build","//:all",
             "--noshow_progress","--color=no","--curses=no","--lockfile_mode=off","--remote_cache=","--disk_cache="]
    start=time.perf_counter_ns();cp=subprocess.run(command,cwd=workspace,capture_output=True,timeout=180)
    (scratch/("bazel-edit.stdout" if edit else "bazel.stdout")).write_bytes(cp.stdout)
    (scratch/("bazel-edit.stderr" if edit else "bazel.stderr")).write_bytes(cp.stderr)
    if expect_error:
        assert cp.returncode!=0
        return {"exit_code":cp.returncode,"stderr":cp.stderr.decode(errors="replace"),"argv":command}
    if cp.returncode:raise RuntimeError("Bazel oracle failed: "+cp.stderr.decode(errors="replace")[-4000:])
    marker="PBE_ORACLE:"
    values=[line.split(marker,1)[1] for line in cp.stderr.decode(errors="replace").splitlines() if marker in line]
    output=(workspace/"bazel-bin/probe.txt").read_text().strip()
    if values:assert values[-1]==output
    return {"value":output,"wall_ns":time.perf_counter_ns()-start,"argv":command,
        "output_sha256":hashlib.sha256(output.encode()).hexdigest(),"source_sha256":hashlib.sha256((workspace/"source.txt").read_bytes()).hexdigest()}


def p09(scratch,config):
    ref=oracle(scratch,config)
    cp=subprocess.run([config["native"]],input=EXPRESSION,text=True,capture_output=True,check=True,timeout=30)
    actual=cp.stdout.strip();assert actual==ref["value"],(actual,ref["value"])
    errors={}
    lambda_source="(lambda x: x + 1)(2)"
    lambda_ref=oracle(scratch/"lambda",config,expression=lambda_source)
    lambda_native=subprocess.run([config["native"]],input=lambda_source,text=True,capture_output=True,check=True)
    assert lambda_native.stdout.strip()==lambda_ref["value"]=="3"
    for label,source in {"unknown":"unknown_symbol", "type":"1 + 'a'"}.items():
        result=subprocess.run([config["native"]],input=source,text=True,capture_output=True,timeout=30)
        assert result.returncode!=0
        errors[label]={"code":result.returncode,"stderr":result.stderr,
            "bazel":oracle(scratch/label,config,expression=source,expect_error=True)}
    # Finite field projection model follows explicit admission; not native codecs.
    def seal(fields):
        for value in fields.values():
            if not (value is None or type(value) in (str,bool)):raise TypeError("unsupported field")
        return canonical(fields)
    encoded=seal({"none":None,"label":"//pkg:t","flag":True})
    decoded=json.loads(encoded);assert "omitted" not in decoded and decoded["none"] is None
    rejected=0
    for bad in ([1],{"x":1},lambda:1,object()):
        try:seal({"bad":bad})
        except TypeError:rejected+=1
    assert rejected==4
    return {"oracle":ref,"starlark_rust":actual,"expression":EXPRESSION,"lambda":lambda_ref,"negative_cases":errors,
        "projection_model":{"none_vs_omitted":True,"unsupported_rejected":rejected},
        "scope":"common expression corpus plus separate model; no generic provider or Bazel load semantics"}


def p10(scratch,config):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.sampling import ALWAYS_OFF
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
    from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord
    received=[];requests=[]
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload=self.rfile.read(int(self.headers["Content-Length"]));requests.append(payload)
            if len(requests)==1:
                self.send_response(503);self.end_headers();return
            data=ExportTraceServiceRequest();data.ParseFromString(payload);received.append(data)
            self.send_response(200);self.send_header("Content-Type","application/x-protobuf");self.end_headers()
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    provider=TracerProvider();exporter=OTLPSpanExporter(endpoint=f"http://127.0.0.1:{server.server_port}/v1/traces",timeout=10)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    with provider.get_tracer("pbe-test").start_as_current_span("action.completed") as span:span.set_attribute("action.id",7)
    provider.shutdown();server.shutdown();server.server_close();thread.join()
    assert len(requests)==2 and len(received)==1 and requests[0]==requests[1]
    off=TracerProvider(sampler=ALWAYS_OFF);tracer=off.get_tracer("required-events")
    db=sqlite3.connect(scratch/"receipts.db");db.execute("PRAGMA synchronous=FULL")
    db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, payload BLOB)")
    for i in range(1000):
        with tracer.start_as_current_span("sampled-off") as span:assert not span.is_recording()
        event=LogRecord(time_unix_nano=i+1,severity_number=9);event.body.string_value="action.completed"
        db.execute("INSERT INTO events VALUES (?,?)",(i,event.SerializeToString()))
    db.commit();count=db.execute("SELECT count(*) FROM events").fetchone()[0];assert count==1000
    db.close();off.shutdown()
    return {"http_attempts":len(requests),"accepted_batches":len(received),"retry_identical":requests[0]==requests[1],
        "required_events_with_sampling_off":count,"scope":"real SDK retry plus separate durable event journal; BEP bridge absent"}


def p11(scratch,config):
    first=oracle(scratch,config);second=oracle(scratch,config,edit=True)
    assert first["output_sha256"]==second["output_sha256"] and first["source_sha256"]!=second["source_sha256"]
    workspace=scratch/"workspace"
    argv=[config["bazel"],"--ignore_all_rc_files","--output_user_root="+str(scratch/"bazel-root"),"--batch","cquery","deps(//:all)","--output=label","--noshow_progress","--color=no","--lockfile_mode=off"]
    cp=subprocess.run(argv,cwd=workspace,capture_output=True,text=True,check=True,timeout=180)
    (scratch/"closure.txt").write_text(cp.stdout,encoding="utf-8")
    for label in ("//:all","//:probe","//:source.txt"):assert label in cp.stdout
    return {"initial":first,"edited":second,"closure":cp.stdout,"closure_argv":argv,
        "real_rule":"unmodified Bazel native.filegroup","qualification":"oracle baseline only; no PBE rule engine exists"}


def p12(scratch,config):
    path=scratch/"composition.db";s=Store(path);m=MerkleMap(s);root=None
    with s.transaction():
        for i in range(1000):root=m.edit(root,f"pkg/{i}",str(i))
        s.bind("view-a","tree",root)
        other=m.edit(root,"pkg/4","changed");s.bind("view-b","tree",other)
        event=s.put("otel-fact",canonical({"event":"view.sealed","views":[root,other]}),[root,other])
        s.bind("journal","event",event)
    s.close();s=Store(path);m=MerkleMap(s)
    with s.exact("view-a","tree","map") as value:assert value is not None
    assert m.lookup(root,"pkg/4")=="4" and m.lookup(other,"pkg/4")=="changed"
    with s.exact("view-a","tree"):
        s.db.execute("DELETE FROM bindings WHERE context='view-a'");s.gc();assert m.lookup(root,"pkg/4")=="4"
    s.close()
    return {"views":2,"keys":1000,"restart":"new connection in same process","isolated_edits":True,
        "lease_gc":True,"scope":"model composition; no whole-engine claim"}


def native_case(scratch,config,mode):
    cp=subprocess.run([config["layout"],mode],capture_output=True,text=True,check=True,timeout=120)
    return json.loads(cp.stdout)


def varint(value):
    out=bytearray()
    while value>127:out.append((value&127)|128);value>>=7
    out.append(value);return bytes(out)


def field(number,payload):return varint((number<<3)|2)+varint(len(payload))+payload


def narrow_log(i):
    # OTLP LogRecord: fixed64 time=1, severity enum=2, AnyValue body=5.
    return b"\x09"+struct.pack("<Q",i+1)+b"\x10\x09"+field(5,field(1,b"action.completed"))


def p15(scratch,config):
    from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord
    official=[]
    for i in range(1000):
        r=LogRecord(time_unix_nano=i+1,severity_number=9);r.body.string_value="action.completed"
        data=narrow_log(i);d=LogRecord();d.ParseFromString(data);assert d==r
        official.append(r)
    def custom():return [narrow_log(i) for i in range(1000)]
    def generated():return [r.SerializeToString() for r in official]
    # Both encode pre-existing semantic fields, but custom construction overhead is included.
    malformed=0
    for payload in (b"\x09",b"\x2a\xff",b"\x00",b"\xff"*20):
        try:LogRecord().ParseFromString(payload)
        except Exception:malformed+=1
    assert malformed==4
    unknown=narrow_log(0)+field(100,b"future");message=LogRecord();message.ParseFromString(unknown)
    assert message.time_unix_nano==1
    return {"messages":1000,"semantic_equality":True,"malformed_rejected":malformed,"samples":paired(custom,generated),
        "scope":"narrow OTLP log encoder; generated decoder handles unknown field, custom decoder not implemented"}


class Catalog:
    def __init__(self,path):self.path=path;path.mkdir(exist_ok=True)
    def put(self,data):
        ident=hashlib.sha256(data).hexdigest();pack=self.path/"pack"
        with pack.open("ab") as f:
            offset=f.tell();f.write(data);f.flush();os.fsync(f.fileno())
        root={"id":ident,"offset":offset,"length":len(data)}
        stage=self.path/"next"
        with stage.open("wb") as f:f.write(canonical(root));f.flush();os.fsync(f.fileno())
        os.replace(stage,self.path/"manifest")
        if os.name!="nt":
            fd=os.open(self.path,os.O_RDONLY);os.fsync(fd);os.close(fd)
        return root
    def get(self):
        root=json.loads((self.path/"manifest").read_bytes())
        if root["offset"]<0 or root["length"]<0:raise ValueError("bad range")
        with (self.path/"pack").open("rb") as f:f.seek(root["offset"]);data=f.read(root["length"])
        if len(data)!=root["length"] or hashlib.sha256(data).hexdigest()!=root["id"]:raise ValueError("checksum mismatch")
        return data


def p16(scratch,config):
    path=scratch/"catalog";c=Catalog(path);rows=[]
    for i in range(100):
        data=(str(i)*100).encode();t,_=timed(lambda:c.put(data));rows.append(t)
        assert Catalog(path).get()==data
    saved=(path/"manifest").read_bytes();(path/"manifest").write_bytes(saved[:len(saved)//2])
    rejected=False
    try:Catalog(path).get()
    except (ValueError,KeyError):rejected=True
    assert rejected
    (path/"manifest").write_bytes(saved)
    with (path/"pack").open("r+b") as f:f.seek(-1,2);f.write(b"!")
    try:c.get()
    except ValueError:pass
    else:raise AssertionError("corrupt pack accepted")
    return {"publications":100,"write_samples":rows,"torn_manifest_rejected":True,"corrupt_pack_rejected":True,
        "decision":"defer custom catalog; no fallback root, transactions, operational state or concurrent GC parity",
        "directory_fsync":os.name!="nt"}
