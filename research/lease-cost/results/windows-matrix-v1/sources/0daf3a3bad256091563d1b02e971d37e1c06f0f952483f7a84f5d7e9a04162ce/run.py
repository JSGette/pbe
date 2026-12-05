"""Rotated frozen-original / timing-off / timing-on comparisons."""
import argparse,hashlib,json,os,shutil,sqlite3,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'research/slice'));from measure import Runner
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(path,value):path.write_text(json.dumps(value,indent=2),encoding='utf-8',newline='\n')
p=argparse.ArgumentParser();p.add_argument('--host',required=True);p.add_argument('--scratch',required=True);p.add_argument('--output',required=True);p.add_argument('--build',required=True)
p.add_argument('--small-db');p.add_argument('--large-db');a=p.parse_args()
scratch=Path(a.scratch).resolve();scratch.mkdir(parents=True,exist_ok=False)
out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=False)
build_path=Path(a.build).resolve();build=json.loads(build_path.read_text());assert build['status']=='pass'
shutil.copytree(build_path.parent,out/'build')
original_build_path=ROOT/f'research/recovery/results/{a.host}-build-v2/build.json'
original_build=json.loads(original_build_path.read_text());original_path=Path(original_build['normal']['worker']['path'])
assert sha(original_path)==original_build['normal']['worker']['sha256']
original=scratch/('original.exe' if os.name=='nt' else 'original');shutil.copy2(original_path,original)
probe=Path(build['binary']['path']);assert sha(probe)==build['binary']['sha256']
shutil.copy2(original_build_path,out/'original-build.json')
runners={'original':Runner(original,out/'native'),'control':Runner(probe,out/'native'),'probe':Runner(probe,out/'native')}
data={'status':'running','host':a.host,'build_sha256':sha(build_path),'original_build_sha256':sha(original_build_path),
      'binaries':{'original':sha(original),'probe':sha(probe)},'sources':{},'fixtures':{},'rows':[],'misses':[]}
for path in [Path(__file__),HERE/'PROTOCOL.md',ROOT/'research/slice/measure.py']:
    digest=sha(path);dest=out/'sources'/digest/path.name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());data['sources'][path.relative_to(ROOT).as_posix()]=digest
def save():write(out/'result.json',data)
save()
for shape,suffix,reuse in [('small','pilot',a.small_db),('large','scale',a.large_db)]:
    fixture_path=ROOT/f'research/g2/results/{a.host}-{suffix}-v1/result.json';fixture=json.loads(fixture_path.read_text())
    shutil.copy2(fixture_path,out/(shape+'-fixture.json'))
    source=Path(fixture['scratch'])/'graph.db'
    if reuse:
        db=Path(reuse).resolve();assert db!=source.resolve() and db.is_relative_to(scratch.parent)
        copied=False
    else:
        db=scratch/(shape+'.db');runners['original'].log({'kind':'fixture_copy_start','source':str(source),'destination':str(db)})
        assert not source.with_name('graph.db-wal').exists() or source.with_name('graph.db-wal').stat().st_size==0
        shutil.copyfile(source,db);source_hash=sha(source);assert sha(db)==source_hash;copied=True
        if shape=='large':assert source_hash==json.loads((ROOT/f'research/g2/results/{a.host}-fixture.json').read_text())['sha256']
    depth=max(map(int,fixture['roots']));root=fixture['roots'][str(depth)]
    data['fixtures'][shape]={'db':str(db),'depth':depth,'root':root['id'],'fixture_sha256':sha(fixture_path),'input_db_sha256':sha(db),'copied_from_original':copied}
    runners['original'].log({'kind':'fixture_ready','shape':shape,**data['fixtures'][shape]});save()
    def command(arm,context):
        common=['--db',db,'--context',context,'--label',root['value']['label'],'--count','100']
        return ['warm',*common] if arm=='original' else [*common,'--instrument','on' if arm=='probe' else 'off']
    arms=['original','control','probe']
    for block in range(5):
        order=arms[block%3:]+arms[:block%3]
        for arm in order:
            row=runners[arm].call(command(arm,fixture['context']));v=row['value']
            assert v['result']['root']==root['id'] and v['record_reads']==100 and len(v['samples'])==100
            if arm=='original':assert v['source_host_access_attempts']==0
            for sample in v['samples']:
                assert sample['lookup']['sql_access']=={'denied':0,'reads':{'bindings':4,'records':5},'writes':{'leases':1}}
                if arm=='probe':
                    for field,names,total in [('acquire_stages',{'begin','binding','file_create','file_lock','file_write','file_sync','lease_insert','record_get','commit'},sample['lookup']['lookup_ns']),('release_stages',{'begin','lease_delete','commit','file_unlock','file_close','file_unlink'},sample['release_ns'])]:
                        stages=sample[field];assert set(stages)==names and all(v[0]==1 for v in stages.values())
                        assert sum(v[1] for v in stages.values())<=total
                elif arm=='control':assert not sample['acquire_stages'] and not sample['release_stages']
            data['rows'].append({'shape':shape,'block':block,'arm':arm,**row});save()
        print(json.dumps({'shape':shape,'block':block,'status':'pass'}),flush=True)
    for arm in arms:
        row=runners[arm].call(command(arm,'0'*64),expect=1);assert 'exact miss' in row['stderr'];data['misses'].append({'shape':shape,'arm':arm,**row})
    dbconn=sqlite3.connect('file:'+db.as_posix()+'?mode=ro',uri=True)
    assert dbconn.execute('SELECT count(*) FROM leases').fetchone()[0]==0
    assert dbconn.execute('PRAGMA foreign_key_check').fetchone() is None
    dbconn.close();data['fixtures'][shape]['postcheck']='leases empty; foreign_key_check passed';save()
data['status']='pass';save();print(json.dumps({'status':'pass','timed_processes':len(data['rows']),'misses':len(data['misses'])}))
