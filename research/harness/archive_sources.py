"""Preserve the exact source revisions named by immutable results."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
DEST=ROOT/"research/source-snapshots";DEST.mkdir(exist_ok=True)


def archive(name,data):
    sha=hashlib.sha256(data).hexdigest();folder=DEST/sha;folder.mkdir(exist_ok=True)
    path=folder/name
    if path.exists():assert path.read_bytes()==data
    else:path.write_bytes(data)
    return sha


for path in list((ROOT/"research/harness").glob("*.py"))+list((ROOT/"research/poc").glob("*.py"))+[ROOT/"research/PROTOCOL.md"]:
    archive(path.name,path.read_bytes())

# Reconstruct only the preserved v1 source whose changes are documented in
# Amendment A, and verify against the pre-existing result's SHA before archiving.
source=(ROOT/"research/harness/integration.py").read_text(encoding="utf-8")
source=source.replace('def oracle(scratch,config,edit=False,expression=EXPRESSION,expect_error=False):\n    scratch.mkdir(parents=True,exist_ok=True)',
                      'def oracle(scratch,config,edit=False):')
source=source.replace("'RESULT = repr('+expression+')", "'RESULT = repr('+EXPRESSION+')")
source=source.replace('    if expect_error:\n        assert cp.returncode!=0\n        return {"exit_code":cp.returncode,"stderr":cp.stderr.decode(errors="replace"),"argv":command}\n','')
start=source.index('    lambda_source=');end=source.index('    for label,source in ',start)
source=source[:start]+source[end:]
source=source.replace('{"unknown":"unknown_symbol", "type":"1 + \'a\'"}.items():','{"lambda":"lambda x: x", "unknown":"unknown_symbol", "type":"1 + \'a\'"}.items():')
source=source.replace('errors[label]={"code":result.returncode,"stderr":result.stderr,\n            "bazel":oracle(scratch/label,config,expression=source,expect_error=True)}','errors[label]={"code":result.returncode,"stderr":result.stderr}')
source=source.replace('"expression":EXPRESSION,"lambda":lambda_ref,"negative_cases":errors','"expression":EXPRESSION,"negative_cases":errors')
source=source.replace('        stage=self.path/"next"\n        with stage.open("wb") as f:f.write(canonical(root));f.flush();os.fsync(f.fileno())',
                      '        stage=self.path/"next";stage.write_bytes(canonical(root))\n        with stage.open("rb") as f:os.fsync(f.fileno())')
expected=json.loads((ROOT/"research/results/windows-v1/P09.json").read_text())["source_sha256"]["integration.py"]
assert hashlib.sha256(source.encode()).hexdigest()==expected
archive("integration.py",source.encode())
protocol=(ROOT/"research/PROTOCOL.md").read_text(encoding="utf-8").split("\n## Amendment A,")[0]
old_protocol=protocol.rstrip()+"\n"
expected=json.loads((ROOT/"research/results/windows-v1/P00.json").read_text())["protocol_sha256"]
assert hashlib.sha256(old_protocol.encode()).hexdigest()==expected
archive("PROTOCOL.md",old_protocol.encode())
count=0
for path in (ROOT/"research/results").glob("*/P??.json"):
    row=json.loads(path.read_text(encoding="utf-8"))
    for name,sha in {**row["source_sha256"],"PROTOCOL.md":row["protocol_sha256"]}.items():
        assert hashlib.sha256((DEST/sha/name).read_bytes()).hexdigest()==sha,(path,name)
        count+=1
print(json.dumps({"verified_result_source_references":count,"snapshots":len(list(DEST.iterdir()))}))
