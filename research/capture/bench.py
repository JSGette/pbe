import argparse, math, statistics
from model import *
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--name',required=True);p.add_argument('--host',required=True);a=p.parse_args()
c=Campaign(a.root,a.version,a.name,a.host);samples=[];oracles=[]
def sample(block,mode,count,batch,**extra):
    row=c.rows[-1];v=row['value']['result']['result']
    samples.append(dict(block=block,mode=mode,count=count,batch=batch,row_id=row['id'],native_ns=row['value']['native_ns'],process_ns=row['process_wall_ns'],parent_rss=row['os_peak_rss_bytes_at_completion'],sampled_tree_rss=row['sampled_tree_peak_rss'],pack_read_bytes=row['value']['result']['pack_read_bytes'],inventory_bytes=row['value']['result']['inventory']['owned_file_bytes'],result=v,**extra))

for block in range(5):
    batches=[1,16,64,256];batches=batches[block%4:]+batches[:block%4]
    for count in [16,256,1024]:
        for batch in batches:
            store,w,m,v=ingress(c,f'b{block}-n{count}-batch{batch}',count,batch=batch);sample(block,'import-fresh',count,batch)
            v=c.call(store,'capture',workspace=str(w),snapshot_format='v2',batch_records=batch)['result'];sample(block,'import-unchanged',count,batch);assert v['snapshot']==model_snapshot(m);verify_catalog(store)
        store,w,m,v=ingress(c,f'b{block}-n{count}-edits',count,batch=64);head=new_head(c,store,v['snapshot']);quarantine(c,w)
        initial=dict(model=m,snapshot=head['snapshot']);edits=[]
        for repeat in range(20):
            ops=[write_op('d0/f0',bytes([repeat%2+100])*1024)]
            head,m=edit_model(c,store,head,m,ops);sample(block,'edit-one',count,1,repeat=repeat);edits.append(dict(ops=ops,snapshot=head['snapshot']))
            assert head['stats']['visited_directories']==2 and head['stats']['changed_bytes']==1024
        for repeat in range(5):
            ops=[write_op(f'd0/f{i}',bytes([repeat+150,i])*512) for i in range(16)]
            head,m=edit_model(c,store,head,m,ops);sample(block,'edit-sixteen',count,16,repeat=repeat);edits.append(dict(ops=ops,snapshot=head['snapshot']))
            assert head['stats']['visited_directories']==32 and head['stats']['changed_bytes']==16384
        assert c.call(store,'query',snapshot=initial['snapshot'],name='d0/f0')['result']['id']==ident('blob',b'\0'*1024).hex()
        verify_catalog(store);oracles.append(dict(block=block,count=count,initial=initial,edits=edits,final_snapshot=head['snapshot']))
    save(c.out/'samples.json',samples);save(c.out/'oracles.json',oracles);print('block',block+1,flush=True)

from capture_summary import summarize
summarize(c.out,a.host)
