import json, statistics
from pathlib import Path
HERE=Path(__file__).parent
roots={'windows':Path('E:/pbe-m0-20261205/g2suite'),
       'wsl':Path('//wsl.localhost/Ubuntu/var/tmp/pbe-m0-20261205/g2suite')}
result={}
for host,root in roots.items():
    data=json.loads((root/'readpath-layout-v2/result.json').read_text(encoding='utf-8'));result[host]=[]
    for n in [0,1,3,64]:
        for layout in ['without-rowid','rowid']:
            rows=[r for r in data['rows'] if r['action']=='read' and r['layout']==layout and len(r['config']['indices'])==n]
            assert len(rows)==5
            vals=[r['value']['result'] for r in rows]
            item={'layout':layout,'chunks':n,'samples':len(rows),
                  'acquire_median_ms':statistics.median(v['lookup']['lookup_ns'] for v in vals)/1e6,
                  'acquire_max_ms':max(v['lookup']['lookup_ns'] for v in vals)/1e6,
                  'integrity_median_ms':statistics.median(v['lookup']['integrity_ns'] for v in vals)/1e6,
                  'operation_median_ms':statistics.median(v['wall_ns'] for v in vals)/1e6,
                  'rss_max_mib':max(r['os_peak_rss_bytes_at_completion'] for r in rows)/2**20,
                  'process_read_bytes_median':statistics.median(r['os_io']['read_bytes'] for r in rows),
                  'process_read_chars_median':statistics.median(r['os_io'].get('read_chars',0) for r in rows)}
            result[host].append(item)
(HERE/'layout-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result))
