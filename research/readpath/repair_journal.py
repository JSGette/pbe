"""One disclosed start-record reconstruction; preserve complete original bytes."""
import gzip,hashlib,json
from pathlib import Path
REPO=Path(__file__).resolve().parents[2];path=REPO/'research/activity/actions.jsonl'
out=REPO/'research/activity/recovery/readpath-20261206';out.mkdir(parents=True,exist_ok=False)
raw=path.read_bytes();lines=raw.splitlines(keepends=True)
ident='224ef920b41a4cf69a376f9fba3f00ac';bad=[]
for n,line in enumerate(lines):
    try:json.loads(line)
    except Exception:bad.append(n)
assert bad==[1977]
assert lines[1977]==b'"research/activity/logs/224ef920b41a4cf69a376f9fba3f00ac.stdout.txt", "timeout_seconds": 120}\n'
row=dict(action='inspect-build-and-run-protocol',argv=['powershell','-NoProfile','-Command','Get-Content -Encoding utf8 research/g2suite/build.py; Get-Content -Encoding utf8 research/g2suite/runner.py; Get-Content -Encoding utf8 research/g2suite/p04_scale.py'],
    cwd=str(REPO),id=ident,kind='command_started',started_at_utc='2026-12-06T04:41:45.911354+00:00',
    stderr=f'research/activity/logs/{ident}.stderr.txt',stdout=f'research/activity/logs/{ident}.stdout.txt',timeout_seconds=120)
end=next(json.loads(line) for i,line in enumerate(lines) if i not in bad and json.loads(line).get('id')==ident)
assert end['kind']=='command_finished' and end['exit_code']==0
for stream in ['stdout','stderr']:assert hashlib.sha256((REPO/row[stream]).read_bytes()).hexdigest()==end[stream+'_sha256']
compressed=gzip.compress(raw,mtime=0);(out/'original-actions.jsonl.gz').write_bytes(compressed)
replacement=(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode();fixed=list(lines);fixed[1977]=replacement;fixed=b''.join(fixed)
for line in fixed.splitlines():json.loads(line)
receipt=dict(retrospective=True,reason='Concurrent Windows text append truncated one read-only inspection start record; complete exec tool response retained the metadata above. No native benchmark receipt was affected.',
    reconstruction_source='exec_command tool result chunk 57fa87, action inspect-build-and-run-protocol, 2026-12-06T04:41:45.911354+00:00; this is a disclosed reconstruction, not original-file provenance',
    original_sha256=hashlib.sha256(raw).hexdigest(),compressed_sha256=hashlib.sha256(compressed).hexdigest(),original_bytes=len(raw),
    replaced_line_1based=1978,damaged_line=lines[1977].decode(),reconstructed_start=row,matching_original_finish=end,
    repaired_prefix_sha256=hashlib.sha256(fixed).hexdigest(),repaired_prefix_bytes=len(fixed),unchanged_other_lines=True)
(out/'reconstruction.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
path.write_bytes(fixed)
print(json.dumps(receipt))
