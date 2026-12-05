"""Paired same-binary baseline/session batches on copied G2 fixtures."""
import argparse,hashlib,json,shutil,sqlite3,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'));from measure import Runner
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,v):Path(p).write_text(json.dumps(v,indent=2),encoding='utf-8',newline='\n')
p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--build',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);p.add_argument('--correctness');a=p.parse_args()
scratch=Path(a.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False);bp=Path(a.build).resolve();build=load(bp)
assert build['status']=='pass' and sha(build['binary']['path'])==build['binary']['sha256']
shutil.copytree(bp.parent,out/'build');r=Runner(build['binary']['path'],out/'native')
correct=Path(a.correctness) if a.correctness else ROOT/f'research/session/results/{a.host}-correctness-v1/result.json'
proof=load(correct);assert proof['status']=='pass' and proof['binary']==build['binary'];shutil.copyfile(correct,out/'correctness.json')
data={'status':'running','host':a.host,'build_sha256':sha(bp),'correctness_sha256':sha(correct),'binary':build['binary'],'sources':{},'fixtures':{},'rows':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md',ROOT/'research/slice/measure.py']:
    h=sha(path);dest=out/'sources'/h/path.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest);data['sources'][path.relative_to(ROOT).as_posix()]=h
def save():write(out/'result.json',data)
save()
for shape,suffix in [('small','pilot'),('large','scale')]:
    fp=ROOT/f'research/g2/results/{a.host}-{suffix}-v1/result.json';fixture=load(fp);shutil.copyfile(fp,out/(shape+'-fixture.json'))
    source=Path(fixture['scratch'])/'graph.db';db=scratch/(shape+'.db');wal=source.with_name(source.name+'-wal')
    assert not wal.exists() or wal.stat().st_size==0
    before=source.stat();r.log({'kind':'copy_start','source':str(source),'destination':str(db)})
    shutil.copyfile(source,db);source_hash=sha(source);assert sha(db)==source_hash
    after=source.stat();assert (before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
    if shape=='large':assert source_hash==load(ROOT/f'research/g2/results/{a.host}-fixture.json')['sha256']
    depth=max(map(int,fixture['roots']));root=fixture['roots'][str(depth)]
    data['fixtures'][shape]={'db':str(db),'depth':depth,'root':root['id'],'fixture_sha256':sha(fp),'input_db_sha256':source_hash,'input_bytes':before.st_size}
    r.log({'kind':'fixture_ready','shape':shape,**data['fixtures'][shape]});save()
    for count in (1,10,100,1000):
        for block in range(5):
            for mode in (['baseline','session'] if block%2==0 else ['session','baseline']):
                row=r.call(['bench','--db',db,'--context',fixture['context'],'--label',root['value']['label'],'--count',count,'--mode',mode]);v=row['value']['value']
                assert v['root']==root['id'] and v['record_reads']==count and len(v['samples'])==count
                assert len(v['release_ns'])==(count if mode=='baseline' else 1)
                for i,s in enumerate(v['samples']):
                    expected={'reads':{'bindings':4,'records':5},'writes':{'leases':1},'denied':0} if mode=='baseline' or i==0 else {'reads':{'bindings':4,'records':4},'writes':{},'denied':0}
                    assert s['lookup']['sql_access']==expected
                    assert s['lookup']['integrity_ns']<=s['lookup']['lookup_ns']<=s['response_ns']
                assert sum(s['response_ns'] for s in v['samples'])+sum(v['release_ns'])<=v['batch_ns']
                data['rows'].append({'shape':shape,'count':count,'block':block,'mode':mode,**row});save()
        print(json.dumps({'shape':shape,'count':count,'status':'pass'}),flush=True)
    con=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True)
    assert con.execute('SELECT count(*) FROM leases').fetchone()[0]==0
    assert con.execute('PRAGMA foreign_key_check').fetchone() is None;con.close()
    data['fixtures'][shape]['postcheck']='leases empty; foreign_key_check passed';save()
data['status']='pass';save();print(json.dumps({'status':'pass','timed_processes':len(data['rows']),'responses':sum(r['count'] for r in data['rows'])}))
