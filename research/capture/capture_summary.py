import argparse, json, math, statistics
from pathlib import Path
def summarize(out, host):
    samples=json.loads((out/'samples.json').read_text(encoding='utf-8'))
    rows=json.loads((out/'rows.json').read_text(encoding='utf-8'))
    groups={}
    for mode,count,batch in sorted({(x['mode'],x['count'],x['batch']) for x in samples}):
        selected=[x for x in samples if (x['mode'],x['count'],x['batch'])==(mode,count,batch)]
        metrics={}
        metric_names=['native_ns','process_ns','parent_rss','sampled_tree_rss','pack_read_bytes','inventory_bytes']
        if all('record_id_calls' in x for x in selected):metric_names.append('record_id_calls')
        for metric in metric_names:
            xs=sorted(x[metric] for x in selected if x[metric] is not None)
            metrics[metric]=dict(observed=len(xs),missing=len(selected)-len(xs),median=statistics.median(xs) if xs else None,p95=xs[math.ceil(.95*len(xs))-1] if xs else None,max=max(xs) if xs else None)
        groups[f'{mode}/{count}/{batch}']=dict(n=len(selected),metrics=metrics)
    result=dict(status='pass',host=host,samples=len(samples),calls=len(rows),groups=groups,scope='five serial blocks; native includes store/control-file reads, process includes ACK observer; capture separate from edits; sampled tree RSS may miss a process/peak and double-count shared pages, missing observations excluded explicitly; parent ACK RSS retained; no device-cold or owner-complete memory claim')
    target=out/'summary.json';assert not target.exists()
    target.write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
    print(json.dumps(dict(samples=len(samples),calls=len(rows),missing_tree_samples=sum(s['sampled_tree_rss'] is None for s in samples))))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--host',required=True);a=p.parse_args();summarize(Path(a.out),a.host)
