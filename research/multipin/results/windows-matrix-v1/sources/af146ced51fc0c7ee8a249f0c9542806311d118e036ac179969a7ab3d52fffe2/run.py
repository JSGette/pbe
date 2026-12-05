"""Distinct-root paired timing with freshly published and reclaimed group CAS."""
import argparse,hashlib,json,shutil,sqlite3,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'));from measure import Runner
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):Path(p).write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n')
def identity(kind,data,refs):
    k=kind.encode();return hashlib.sha256(b'PBE/native-slice/record/v1\0'+len(k).to_bytes(8,'little')+k+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little')+''.join(refs).encode()).hexdigest()
p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--build',required=True);p.add_argument('--correctness',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);a=p.parse_args()
scratch=Path(a.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False);out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
bp=Path(a.build).resolve();build=load(bp);proof=load(a.correctness);assert build['status']=='pass' and proof['status']=='pass' and proof['binary']==build['binary'];assert sha(build['binary']['path'])==build['binary']['sha256']
shutil.copytree(bp.parent,out/'build');shutil.copyfile(a.correctness,out/'correctness.json');r=Runner(build['binary']['path'],out/'native')
data={'status':'running','host':a.host,'build_sha256':sha(bp),'correctness_sha256':sha(a.correctness),'binary':build['binary'],'sources':{},'fixtures':{},'rows':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md',ROOT/'research/slice/measure.py']:
    h=sha(path);dest=out/'sources'/h/path.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);data['sources'][path.relative_to(ROOT).as_posix()]=h
def save():write(out/'result.json',data)
save()
for shape,suffix in [('small','pilot'),('large','scale')]:
    fp=ROOT/f'research/g2/results/{a.host}-{suffix}-v1/result.json';fixture=load(fp);shutil.copyfile(fp,out/(shape+'-fixture.json'))
    source=Path(fixture['scratch'])/'graph.db';db=scratch/(shape+'.db');wal=source.with_name(source.name+'-wal');assert not wal.exists() or wal.stat().st_size==0
    before=source.stat();r.log({'kind':'copy_start','source':str(source),'destination':str(db)});shutil.copyfile(source,db);source_hash=sha(source);assert sha(db)==source_hash
    after=source.stat();assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
    if shape=='large':assert source_hash==load(ROOT/f'research/g2/results/{a.host}-fixture.json')['sha256']
    depth=max(map(int,fixture['roots']));child=fixture['roots'][str(depth)]['id'];seedrow=r.call(['seed','--db',db,'--count',1024,'--child',child]);seed=seedrow['value']['value']
    roots=[]
    for i in range(1024):
        raw=json.dumps({'context':'group-context','label':f'//:g{i:04}','child':child,'version':0},sort_keys=True,separators=(',',':')).encode();roots.append(identity('target',raw,[child]))
    assert seed['roots']==roots and len(set(roots))==1024 and seed['children']==[child]*1024
    data['fixtures'][shape]={'db':str(db),'shared_child_depth':depth,'shared_child':child,'roots':roots,'fixture_sha256':sha(fp),'input_db_sha256':source_hash,'input_bytes':before.st_size,'seed':seedrow,'prepared_bytes':db.stat().st_size};save()
    for count in (1,10,100,1000):
        group_id=identity('pin-group',b'group-v1',roots[:count])
        for block in range(5):
            for mode in (['baseline','group'] if block%2==0 else ['group','baseline']):
                con=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True);assert con.execute('SELECT EXISTS(SELECT 1 FROM records WHERE id=?)',[group_id]).fetchone()[0]==0;con.close()
                r.log({'kind':'group_absent_before','shape':shape,'count':count,'block':block,'mode':mode,'group_id':group_id})
                row=r.call(['bench','--db',db,'--count',count,'--mode',mode]);v=row['value']['value']
                assert v['roots']==roots[:count] and v['record_reads']==count and len(v['samples'])==count and v['group_id']==group_id and v['group_absent_after']
                assert len(v['release_ns'])==(count if mode=='baseline' else 1)
                for s in v['samples']:
                    expected={'reads':{'bindings':4,'records':5},'writes':{'leases':1},'denied':0} if mode=='baseline' else {'reads':{'bindings':4,'records':4},'writes':{},'denied':0}
                    assert s['lookup']['sql_access']==expected;assert s['lookup']['integrity_ns']<=s['lookup']['lookup_ns']<=s['read_api_ns']<=s['response_ns']
                extra=0
                if mode=='group':
                    assert v['pin']['members']==count and v['pin']['group_id']==group_id and v['close']['reclaimed']
                    assert v['pin']['sql_access']=={'reads':{'bindings':4*count,'records':2*count+5},'writes':{'edges':count,'leases':1,'records':1},'denied':0}
                    assert v['pin']['retained_key_bytes']==13+72*count;assert v['pin']['pin_ns']<=v['samples'][0]['response_ns'];extra=v['close']['reclaim_ns']
                else:assert v['pin'] is None and v['close'] is None
                assert sum(s['response_ns'] for s in v['samples'])+sum(v['release_ns'])+extra<=v['batch_ns']
                data['rows'].append({'shape':shape,'count':count,'block':block,'mode':mode,**row});save()
        print(json.dumps({'shape':shape,'count':count,'status':'pass'}),flush=True)
    con=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True);assert con.execute('SELECT count(*) FROM leases').fetchone()[0]==0;assert con.execute('PRAGMA foreign_key_check').fetchone() is None
    data['fixtures'][shape].update(postcheck='leases empty; foreign_key_check passed',final_bytes=db.stat().st_size,freelist_pages=con.execute('PRAGMA freelist_count').fetchone()[0]);con.close();save()
data['status']='pass';save();print(json.dumps({'status':'pass','timed_processes':len(data['rows']),'responses':sum(r['count'] for r in data['rows'])}))
