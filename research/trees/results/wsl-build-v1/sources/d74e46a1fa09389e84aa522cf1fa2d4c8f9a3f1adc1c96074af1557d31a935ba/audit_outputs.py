"""Independent host-local byte reread after measurement, without changing receipts."""
import argparse,hashlib,json
from pathlib import Path
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def expected(directory):
    oracle=load(directory/'oracle-1000.json')['providers']['bundle'];hashes=load(directory/'manifest-1000.json');items=[]
    for field in ('files','default_runfiles','data_runfiles'):
        for artifact in oracle[field]:
            path=Path(field)/('_main' if field!='files' else '')/artifact['path'];items.append([path.as_posix(),hashes[artifact['path']]])
    return oracle,sorted(items)
def main():
    p=argparse.ArgumentParser();p.add_argument('--result',required=True);a=p.parse_args();directory=Path(a.result).resolve();oracle,items=expected(directory);count=0
    result=load(directory/('benchmark.json' if (directory/'benchmark.json').exists() else 'check.json'))
    for name in result['cases']:
        folder=directory/'cases'/name;row=load(folder/'receipt.json');spec=load(folder/'request.json') if row['children'] else None
        receipt=folder/'outputs-audit.json';assert not receipt.exists();children=[]
        for child in row['children']:
            if not child['success']:continue
            output=Path(spec['jobs'][child['index']]['out']);provider=load(output/'provider.json');assert provider==oracle
            actual=[[rel,sha(output/rel)] for rel,_ in items];assert actual==items
            children.append({'index':child['index'],'files':len(actual),'provider_canonical_sha256':canonical(provider),'file_path_digest_list_sha256':canonical(actual),'source_receipt_sha256':sha(folder/'receipt.json')});count+=1
        receipt.write_text(json.dumps({'status':'pass','auditor_sha256':sha(Path(__file__)),'children':children},indent=2),encoding='utf-8',newline='\n')
    print(json.dumps({'status':'pass','jobs_reread':count,'files_per_job':len(items)}))
if __name__=='__main__':main()
