"""Post-hoc phase attribution; retains the frozen 30-observation acceptance set."""
import argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args()
base=Path(a.root);out=base/f'namespace-prefix-{a.host}-final-comparison'
samples=json.loads((out/'samples.json').read_text());tail=[s for s in samples if s['study']=='tail'];assert len(tail)==120
rows=[]
for s in tail:
 rows.append({k:s[k] for k in ['block','action','version','native_ns','cpu_ns','phase_trace']})
value=dict(host=a.host,post_hoc=True,acceptance_set_unchanged=True,observations=rows,
 limitation='Nested phases overlap; process CPU is quantized on Windows. Phase location does not identify a physical-device or competing-process cause.')
data=json.dumps(value,indent=2);(out/'tail-diagnostics.json').write_text(data,encoding='utf-8',newline='\n');(Path(__file__).parent/f'{a.host}-tail-diagnostics.json').write_text(data,encoding='utf-8',newline='\n')
print(json.dumps(dict(host=a.host,observations=len(rows),acceptance_set_unchanged=True)))
