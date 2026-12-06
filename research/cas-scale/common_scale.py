import hashlib,importlib.util,json,math,shutil,sqlite3,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'composition'))
from common import Campaign,save,sha,ident,verify_catalog,MiB
spec=importlib.util.spec_from_file_location('budget_proof_oracle',HERE.parent/'budget/proof.py');budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
def oracle(shape,n):
    blob=ident('blob',b'7\n');plan=ident('plan',json.dumps(dict(count=n,shape=shape),sort_keys=True,separators=(',',':')).encode(),[blob]);ctx=ident('context',b'composition/v1',[plan]);value={'chain':n+6,'fanout':7*n+n*(n+1)//2,'stream':7*n+n*(n+1)//2,'hot':8*n,'fanin':8*n}[shape]
    return dict(context=ctx.hex(),root=ident('target',value.to_bytes(8,'little',signed=True),[ctx]).hex(),value=value)
class Scale(Campaign):
    def __init__(self,*args):
        super().__init__(*args);self.monitor=False
        for p in HERE.iterdir():
            if p.suffix in ['.py','.rs','.md']:shutil.copy2(p,self.out/'harness'/('scale-'+p.name))
    def call(self,path,action='inspect',**kw):
        kw.setdefault('ram_mib',512);result=super().call(path,action,**kw);row=self.rows[-1]
        if row['value'] and row['value'].get('memory_budget'):
            budget.budget_check(row['value']['memory_budget']['last_operation'],kw['ram_mib']*MiB)
            assert row['os_peak_rss_bytes_at_completion']<=kw['ram_mib']*MiB
        return result
    def corpus(self,path,count):
        row=self.runner.call(dict(op='composition',action='corpus',path=str(path),count=count,ram_mib=512));save(self.out/'corpus-row.json',row);budget.budget_check(row['value']['memory_budget']['last_operation'],512*MiB);assert row['os_peak_rss_bytes_at_completion']<=512*MiB;return row['value']['result']
    def seal(self,path,shape,n):
        source=self.out/'source';source.write_bytes(b'7\n');v=self.call(path,'seal',source=str(source),shape=shape,count=n)['result'];source.unlink();o=oracle(shape,n);assert v['context']==o['context'];return o
def verify_corpus(path,all_rows=False):
    m=json.loads((path/'corpus.json').read_text());count=m['count'];assert (path/'sorted.bin').stat().st_size==count*40;h=hashlib.sha256();previous=b'';seen=bytearray(count) if all_rows else None;rows=0
    with (path/'sorted.bin').open('rb') as f:
        while chunk:=f.read(4000000):
            h.update(chunk)
            if all_rows:
                for pos in range(0,len(chunk),40):
                    key=chunk[pos:pos+32];raw=chunk[pos+32:pos+40];i=int.from_bytes(raw,'little');assert i<count and not seen[i] and key>previous and key==ident('unrelated',raw);seen[i]=1;previous=key;rows+=1
    assert h.hexdigest()==m['sha256'];assert not all_rows or rows==count and all(seen);return dict(count=count,sha256=m['sha256'],fully_recomputed=all_rows)
def queries(corpus,target,count,seed,out):
    h=hashlib.sha256();total=0;mask=(1<<64)-1
    with (corpus/'sorted.bin').open('rb') as f,out.open('xb') as dest:
        for _ in range(count):
            seed=(seed*6364136223846793005+1442695040888963407)&mask;f.seek(seed%target*40);row=f.read(40);assert len(row)==40 and row[:32]==ident('unrelated',row[32:]);dest.write(row);h.update(row);total=(total+int.from_bytes(row[32:],'little'))&mask
    return dict(reads=count,id_sum=total,trace_sha256=h.hexdigest())
def verify_read(v,o):assert all(v[k]==x for k,x in o.items()) and v['pack_read_bytes']==34*o['reads']
