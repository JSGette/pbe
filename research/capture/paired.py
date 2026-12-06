import argparse
from model import *
from capture_summary import summarize
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);samples=[];oracles=[]
def sample(block,mode,count,batch,**extra):
    row=c.rows[-1];v=row['value']['result']['result']
    samples.append(dict(block=block,mode=mode,count=count,batch=batch,row_id=row['id'],native_ns=row['value']['native_ns'],process_ns=row['process_wall_ns'],parent_rss=row['os_peak_rss_bytes_at_completion'],sampled_tree_rss=row['sampled_tree_peak_rss'],pack_read_bytes=row['value']['result']['pack_read_bytes'],inventory_bytes=row['value']['result']['inventory']['owned_file_bytes'],record_id_calls=row['value']['record_id_calls'],result=v,**extra))
for block in range(5):
    for count in [16,1024]:
        modes=['reference','indexed'] if block%2==0 else ['indexed','reference']
        for mode in modes:
            c.reference_put=mode=='reference'
            saved=None
            for batch in [64,256]:
                store,w,m,v=ingress(c,f'b{block}-n{count}-{mode}-batch{batch}',count,batch=batch);sample(block,mode+'-import',count,batch)
                if batch==64:saved=(store,w,m,v)
            store,w,m,v=saved;head=new_head(c,store,v['snapshot']);quarantine(c,w);initial=dict(model=m,snapshot=head['snapshot']);edits=[]
            for repeat in range(5):
                ops=[write_op('d0/f0',bytes([repeat%2+100])*1024)]
                head,m=edit_model(c,store,head,m,ops);sample(block,mode+'-edit-one',count,1,repeat=repeat);edits.append(dict(ops=ops,snapshot=head['snapshot']))
            for repeat in range(5):
                ops=[write_op(f'd0/f{i}',bytes([repeat+150,i])*512) for i in range(16)]
                head,m=edit_model(c,store,head,m,ops);sample(block,mode+'-edit-sixteen',count,16,repeat=repeat);edits.append(dict(ops=ops,snapshot=head['snapshot']))
            assert c.call(store,'query',snapshot=initial['snapshot'],name='d0/f0')['result']['id']==ident('blob',b'\0'*1024).hex()
            verify_catalog(store);oracles.append(dict(block=block,count=count,mode=mode,initial=initial,edits=edits,final_snapshot=head['snapshot']))
    save(c.out/'samples.json',samples);save(c.out/'oracles.json',oracles);print('paired block',block+1,flush=True)
summarize(c.out,a.host)
