"""Capture dependency versions/features/licenses and exact used OTLP descriptors."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[2]
process=subprocess.run(["cargo","metadata","--locked","--format-version","1","--manifest-path",str(ROOT/"research/native/Cargo.toml")],capture_output=True,text=True,encoding="utf-8")
if process.stderr:print(process.stderr)
process.check_returncode()
metadata=json.loads(process.stdout)
features={n["id"]:n["features"] for n in metadata["resolve"]["nodes"]}
packages=[{"name":p["name"],"version":p["version"],"license":p["license"],"source":p["source"],"features":features.get(p["id"],[])} for p in metadata["packages"]]
python=[{"name":d.metadata["Name"],"version":d.version,"license":d.metadata.get("License-Expression") or d.metadata.get("License")} for d in importlib.metadata.distributions()]
record={"rust":packages,"python":sorted(python,key=lambda x:x["name"].lower()),"scope":"Cargo metadata includes target-specific lock closure; not a linked-size or production dependency budget claim"}
(ROOT/"research/results/dependency-ledger.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
from opentelemetry.proto.logs.v1.logs_pb2 import LogRecord
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
descriptors={}
def visit(file):
    if file.name in descriptors:return
    descriptors[file.name]={"sha256":hashlib.sha256(file.serialized_pb).hexdigest(),"bytes":len(file.serialized_pb)}
    for child in file.dependencies:visit(child)
visit(LogRecord.DESCRIPTOR.file);visit(ExportTraceServiceRequest.DESCRIPTOR.file)
(ROOT/"research/results/proto-descriptors.json").write_text(json.dumps(descriptors,indent=2),encoding="utf-8")
print(json.dumps({"rust_packages":len(packages),"python_distributions":len(python),"otlp_descriptor_files":len(descriptors)}))
