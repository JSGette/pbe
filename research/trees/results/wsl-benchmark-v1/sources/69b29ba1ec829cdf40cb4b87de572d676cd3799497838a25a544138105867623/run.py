"""Independent Merkle oracle and immutable CAS source-tree campaign receipts."""
import argparse,copy,hashlib,importlib.util,json,os,platform,shutil,sqlite3,statistics,subprocess,sys,time
from pathlib import Path
from prepare import snapshot
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(value):return hashlib.sha256(value).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,sort_keys=True),encoding='utf-8',newline='\n')
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def events(path):
    result=[]
    for line in Path(path).read_text(encoding='utf-8',errors='replace').splitlines():
        try:result.append(json.loads(line))
        except json.JSONDecodeError:pass
    return result
def oracle(workspace,cas):
    workspace=workspace.resolve();cas=cas.resolve();objects={};files={};directories={}
    def walk(folder,relative):
        entries=[]
        for path in sorted(folder.iterdir(),key=lambda p:p.name):
            if path==cas:continue
            assert not path.is_symlink()
            name=(relative+'/' if relative else '')+path.name
            if path.is_dir():id=walk(path,name);kind='directory';executable=False
            else:
                id=sha(path);kind='file';executable=bool(path.stat().st_mode&0o111) if os.name!='nt' else False
                files[name]={'digest':id,'size':path.stat().st_size,'executable':executable}
            entries.append({'name':path.name,'kind':kind,'digest':id,'executable':executable})
        body={'entries':entries,'protocol':'pbe-source-tree/v1'};id=digest(encoded(body));objects[id]=body;directories[relative]=id;return id
    tree=walk(workspace,'');excluded=[cas.relative_to(workspace).as_posix()] if cas.is_relative_to(workspace) else []
    descriptor={'protocol':'pbe-source-tree/v1','profile':'portable-ascii-v1','tree':tree,'excludes':excluded};root=digest(encoded(descriptor));objects[root]=descriptor
    return {'root':root,'descriptor':descriptor,'objects':objects,'files':files,'directories':directories}
def small_files():return {'src/a.txt':b'A\n','src/nested/b.txt':b'B\n','lib/c.bin':b'\0C','README':b'readme\n','.hidden':b'hidden\n'}
class Campaign:
    def __init__(self,a):
        self.a=a;self.out=Path(a.output).resolve();self.out.mkdir(parents=True,exist_ok=False);self.work=Path(a.work).resolve();self.work.mkdir(parents=True,exist_ok=False)
        self.build=read(a.build);assert self.build['status']=='pass'
        self.data={'host':platform.platform(),'mode':a.mode,'build':str(Path(a.build).resolve()),'build_sha256':sha(a.build),'binaries':{m:self.build[m] for m in ('normal','probe')},'sources':snapshot(self.out),'cases':[],'assertions':[],'capabilities':[]}
        for path in [ROOT/'research/actions/run.py',ROOT/'research/actions/verify.py',ROOT/'research/actions/action_fixture.bzl']:
            id=sha(path);target=self.out/'sources'/id/path.name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes());self.data['sources'][path.relative_to(ROOT).as_posix()]=id
        for mode in ('normal','probe'):
            for value in self.build[mode].values():assert sha(value['path'])==value['sha256']
        self.flush()
    def flush(self):save(self.out/'campaign.json',self.data)
    def check(self,name,value):self.data['assertions'].append({'name':name,'pass':bool(value)});self.flush();assert value,name
    def fixture(self,name,files=None,reverse=False):
        folder=self.work/name;ws=folder/'workspace';ws.mkdir(parents=True);files=small_files() if files is None else files
        for name,value in sorted(files.items(),reverse=reverse):
            path=ws/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value)
        (ws/'empty').mkdir();return {'folder':folder,'ws':ws,'cas':folder/'cas'}
    def quarantine(self,f):
        source=f['ws'].resolve();target=f['folder']/'quarantined';assert source.is_relative_to(self.work) and target.is_relative_to(self.work);source.rename(target);self.check('workspace quarantined',not f['ws'].exists())
    def db(self,cas):
        path=cas/'control/actions.db'
        if not path.exists():return []
        with sqlite3.connect(path) as db:return [dict(zip(('root','record_hash'),row)) for row in db.execute('SELECT root,record_hash FROM source_snapshots ORDER BY root')]
    def tree(self,name,f,op='snapshot',root=None,path='',mode='normal',pause=None,intervene=None,success=True,expect=None):
        folder=self.out/'cases'/name;folder.mkdir(parents=True,exist_ok=False);stdout=folder/'stdout.jsonl';stderr=folder/'stderr.txt'
        before=oracle(f['ws'],f['cas']) if op=='snapshot' and success and not intervene else expect
        argv=[self.build[mode]['tree']['path'],'--cas',str(f['cas']),'--op',op]
        if op=='snapshot':argv+=['--workspace',str(f['ws'])]
        else:argv+=['--root',root,'--path',path]
        env=os.environ.copy();markers=folder/'markers'
        if pause:markers.mkdir();env.update(PBE_LIFETIME_PAUSE=pause,PBE_LIFETIME_MARKERS=str(markers))
        intervention=None;start=time.perf_counter()
        with stdout.open('wb') as out,stderr.open('wb') as err:
            process=subprocess.Popen(argv,cwd=f['folder'],env=env,stdout=out,stderr=err)
            try:
                if intervene:
                    deadline=time.monotonic()+30
                    while not list(markers.glob('*.json')) and time.monotonic()<deadline:
                        assert process.poll() is None,'exited before hook';time.sleep(.002)
                    marker=next(markers.glob('*.json'));intervention={'point':pause,'operation':intervene,'marker':{'data':read(marker),'sha256':sha(marker),'name':marker.name}}
                    if intervene=='kill':process.kill()
                    else:
                        (f['ws']/'src/a.txt').write_bytes(b'mutated-between-passes\n');marker.with_suffix('.continue').write_text('continue',encoding='utf-8')
                process.wait()  # blocking wait keeps timing free of timeout polling
            except BaseException:
                if process.poll() is None:process.kill();process.wait()
                raise
        elapsed=time.perf_counter()-start;ev=events(stdout);finished=next((x for x in ev if x['event']=='tree_finished'),None);candidate=next((x for x in ev if x['event']=='source_candidate'),None)
        receipt={'name':name,'argv':argv,'cwd':str(f['folder']),'env_probe':{k:v for k,v in env.items() if k.startswith('PBE_LIFETIME_')},'exit_code':process.returncode,'wall_seconds':elapsed,'operation':op,'root_argument':root,'path_argument':path,'finished':finished,'candidate':candidate,'expected':before,'intervention':intervention,'registered_roots':self.db(f['cas']),'files':{x:sha(folder/x) for x in ('stdout.jsonl','stderr.txt')}}
        if finished and op=='snapshot':
            assert before and finished['root']==before['root'] and finished['tree']==before['descriptor']['tree']
            receipt['cas_hashes']={id:sha(f['cas']/'blobs'/(id+'.blob')) for id in set(before['objects'])|{v['digest'] for v in before['files'].values()}}
            assert all(k==v for k,v in receipt['cas_hashes'].items())
            assert any(row['root']==finished['root'] for row in receipt['registered_roots'])
            receipt['cas_layout']=sorted(p.name for p in f['cas'].iterdir());assert receipt['cas_layout']==['blobs','control','incoming']
        save(folder/'receipt.json',receipt);self.data['cases'].append({'name':name,'receipt':str((folder/'receipt.json').relative_to(self.out)),'sha256':sha(folder/'receipt.json')});self.flush()
        self.check(name+' expected status',(process.returncode==0 and finished is not None)==success)
        print(json.dumps({'case':name,'exit':process.returncode,'seconds':elapsed,'root':finished and finished.get('root')}),flush=True);return receipt

def check(c):
    f=c.fixture('base');base=c.tree('base',f);root=base['finished']['root'];model=base['expected']
    again=c.tree('unchanged',f);c.check('unchanged root and zero new objects',again['finished']['root']==root and again['finished']['capture']['new_objects']==0)
    clone=c.fixture('reverse-location',reverse=True);r=c.tree('reverse-location',clone);c.check('canonical creation order/location',r['finished']['root']==root)
    roots={}
    for kind in ('edit','add','delete','rename','empty-dir'):
        g=c.fixture(kind);g['cas']=f['cas']
        if kind=='edit':(g['ws']/'src/a.txt').write_bytes(b'changed\n')
        elif kind=='add':(g['ws']/'src/new.txt').write_bytes(b'new\n')
        elif kind=='delete':(g['ws']/'src/a.txt').unlink()
        elif kind=='rename':(g['ws']/'src/a.txt').rename(g['ws']/'src/renamed.txt')
        else:(g['ws']/'added-empty').mkdir()
        r=c.tree(kind,g);roots[kind]=r['finished']['root'];c.check(kind+' changes root',roots[kind]!=root)
        c.check(kind+' reuses unrelated subtrees',r['expected']['directories']['lib']==model['directories']['lib'] and r['expected']['directories']['src/nested']==model['directories']['src/nested'])
        if kind=='edit':c.check('one leaf changes leaf-parent-root-descriptor only',r['finished']['capture']['new_objects']==4)
    c.quarantine(f)
    for op,path in [('read','src/a.txt'),('stat','src/a.txt'),('stat','src/missing.txt'),('stat','SRC/a.txt'),('list',''),('list','src'),('list','empty'),('glob','**/*.txt'),('glob','*.txt'),('glob','src/?.txt'),('glob','**/missing*')]:
        r=c.tree('query-'+str(len(c.data['cases'])),f,op,root,path,expect=model);v=r['finished']
        if op=='read':c.check('old root byte read',bytes.fromhex(v['hex'])==b'A\n')
        elif op=='stat':c.check('exact case/missing observation',v['missing']==(path!='src/a.txt'))
        elif op=='list':c.check('directory enumeration',v['entries']==model['objects'][model['directories'][path]]['entries'])
        else:c.check('glob result',v['paths']==(['src/a.txt','src/nested/b.txt'] if path=='**/*.txt' else ['src/a.txt'] if path=='src/?.txt' else []))
    for op,path in [('read','src/missing.txt'),('read','src'),('list','README'),('stat','../src'),('stat','/src'),('stat','src//a.txt'),('stat','src\\a.txt'),('stat','CON'),('glob','[ab]*'),('glob','../**'),('read','README/child')]:
        c.tree('reject-query-'+str(len(c.data['cases'])),f,op,root,path,success=False)
    for name in ('bad name','naïve'):
        g=c.fixture('invalid-name-'+str(len(c.data['cases'])));(g['ws']/name).write_bytes(b'bad');c.tree('reject-name-'+str(len(c.data['cases'])),g,success=False)
    g=c.fixture('exclude');g['cas']=g['ws']/'.pbe-cas';a=c.tree('exclude-cas',g);b=c.tree('exclude-cas-again',g);c.check('explicit CAS exclusion is stable',a['finished']['root']==b['finished']['root'] and a['finished']['excludes']==['.pbe-cas'])
    g=c.fixture('inside-cas');g['cas']=g['folder'];c.tree('reject-workspace-inside-cas',g,success=False)
    g=c.fixture('oversize-read',{'large':b'X'*1048577});r=c.tree('large-file-snapshot',g);c.tree('reject-large-read',g,'read',r['finished']['root'],'large',success=False)
    g=c.fixture('execute-bit');r=c.tree('execute-bit-base',g)
    if os.name!='nt':
        (g['ws']/'src/a.txt').chmod(0o755);s=c.tree('execute-bit-changed',g);c.check('execute bit changes root without byte change',s['finished']['root']!=r['finished']['root'] and s['expected']['files']['src/a.txt']['digest']==r['expected']['files']['src/a.txt']['digest']);c.data['capabilities'].append({'name':'posix_execute_bit','status':'tested'})
    else:c.data['capabilities'].append({'name':'posix_execute_bit','status':'not_available','policy':'false on Windows'})
    g=c.fixture('symlink')
    try:
        os.symlink('src/a.txt',g['ws']/'link');c.tree('reject-symlink',g,success=False);c.data['capabilities'].append({'name':'filesystem_symlink_rejection','status':'tested'})
    except OSError as error:c.data['capabilities'].append({'name':'filesystem_symlink_rejection','status':'not_available','error':str(error)})
    if os.name=='nt':
        g=c.fixture('junction');target=g['folder']/'target';target.mkdir();link=g['ws']/'junction'
        script="New-Item -ItemType Junction -Path '"+str(link).replace("'","''")+"' -Value '"+str(target).replace("'","''")+"'"
        argv=['powershell','-NoProfile','-NonInteractive','-Command',script];r=subprocess.run(argv,capture_output=True,encoding='utf-8',errors='replace')
        save(c.out/'junction-creation.json',{'argv':argv,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
        c.data['capabilities'].append({'name':'directory_junction_rejection','status':'tested' if r.returncode==0 else 'not_available','creation_receipt':'junction-creation.json','sha256':sha(c.out/'junction-creation.json')})
        if r.returncode==0:c.tree('reject-junction',g,success=False)
    for kind in ('file','directory','descriptor','registration','case-collision','reserved-name'):
        g=c.fixture('corrupt-'+kind);r=c.tree('corrupt-'+kind+'-seed',g);root=r['finished']['root'];model=r['expected']
        if kind in ('file','directory','descriptor'):
            id=model['files']['src/a.txt']['digest'] if kind=='file' else model['directories']['src'] if kind=='directory' else root
            blob=g['cas']/'blobs'/(id+'.blob');blob.write_bytes(b'corrupt') if kind!='directory' else blob.unlink()
        elif kind=='registration':
            with sqlite3.connect(g['cas']/'control/actions.db') as db:db.execute("UPDATE source_snapshots SET record_hash='bad'")
        else:
            entries=[{'name':name,'kind':'file','digest':model['files']['src/a.txt']['digest'],'executable':False} for name in (['A.txt','a.txt'] if kind=='case-collision' else ['CON'])]
            body={'protocol':'pbe-source-tree/v1','entries':entries};id=digest(encoded(body));(g['cas']/'blobs'/(id+'.blob')).write_bytes(encoded(body));descriptor={**model['descriptor'],'tree':id};root=digest(encoded(descriptor));(g['cas']/'blobs'/(root+'.blob')).write_bytes(encoded(descriptor))
            with sqlite3.connect(g['cas']/'control/actions.db') as db:db.execute('INSERT INTO source_snapshots VALUES (?,?)',(root,digest(encoded([root,'portable-ascii-v1']))))
        c.quarantine(g);c.tree('reject-corrupt-'+kind,g,'read',root,'src/a.txt',success=False)
    for point,action in [('source-before-validation','mutate'),('source-before-publish','kill'),('source-after-publish','kill')]:
        g=c.fixture(point);r=c.tree(point,g,mode='probe',pause=point,intervene=action,success=False);root=r['candidate']['root'];committed=point=='source-after-publish'
        c.check(point+' registration boundary',any(x['root']==root for x in r['registered_roots'])==committed);c.quarantine(g);q=c.tree(point+'-query',g,'read',root,'src/a.txt',success=committed)
        if committed:c.check('published root survives crash source-free',bytes.fromhex(q['finished']['hex'])==b'A\n')
    integration(c);c.data['status']='pass';c.flush()

def integration(c):
    spec=importlib.util.spec_from_file_location('action_campaign',ROOT/'research/actions/run.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    a=argparse.Namespace(output=str(c.out/'integration'),work=str(c.work/'integration'),build=c.a.build,bazel=c.a.bazel,mode='integration');ac=module.Campaign(a)
    oracle_f=ac.fixture('oracle');ac.oracle('snapshot-diamond',oracle_f)
    f=ac.fixture('base');r=c.tree('integration-snapshot',f);ac.quarantine(f);cold=ac.batch('snapshot-cold',f,source_root=r['finished']['root']);warm=ac.batch('snapshot-warm',f,context=cold['context']);ac.check('snapshot-only warm',warm['finished']['executed']==0)
    for name,overrides,count in [('unrelated',None,0),('source-edit',{'inputs/a':b'new-source\n'},4)]:
        g=ac.fixture(name,overrides=overrides);g['cas']=f['cas']
        if name=='unrelated':(g['ws']/'unrelated').write_bytes(b'not an action input')
        tree=c.tree('integration-'+name,g);ac.quarantine(g);batch=ac.batch(name,g,source_root=tree['finished']['root']);ac.check(name+' AC reuse',batch['finished']['executed']==count and batch['context']!=cold['context'])
    old_path=ROOT/'research/actions/results'/('windows-check-v3' if os.name=='nt' else 'wsl-check-v2')/'cases/cold/receipt.json';old=read(old_path)
    folder=ac.work/'legacy-v1';folder.mkdir();cas=folder/'cas';shutil.copytree(Path(old['cas']),cas)
    legacy={'folder':folder,'ws':folder/'absent-workspace','tool':folder/'absent-tool','cas':cas,'expected':old['expected']}
    migrated=ac.batch('legacy-v1-resume',legacy,context=old['context']);ac.check('actual v0.14 context source-free compatibility',migrated['finished']['executed']==0)
    ac.data['legacy_v1']={'receipt':old_path.relative_to(ROOT).as_posix(),'sha256':sha(old_path),'context':old['context'],'policy':'copy closed prior experiment CAS; original state unchanged'}
    ac.data['status']='pass';ac.flush();c.data['integration']={'campaign':'integration/campaign.json','sha256':sha(c.out/'integration/campaign.json')};c.flush()

def benchmark(c):
    rows=[]
    files={f'd{i//50:02}/f{i:04}.txt':(f'file-{i}\n'.encode()*16) for i in range(1000)}
    for i in range(5):
        f=c.fixture('cycle-'+str(i),files);cold=c.tree(f'{i}-cold',f);unchanged=c.tree(f'{i}-unchanged',f)
        (f['ws']/'d00/f0000.txt').write_bytes(b'edited\n'*16);edit=c.tree(f'{i}-edit',f)
        c.check('snapshot reuse '+str(i),cold['finished']['root']==unchanged['finished']['root'] and unchanged['finished']['capture']['new_objects']==0 and edit['finished']['capture']['new_objects']==4)
        c.quarantine(f);query=c.tree(f'{i}-query',f,'glob',edit['finished']['root'],'**/*.txt');c.check('source-free glob '+str(i),query['finished']['paths']==sorted(files))
        rows.append({k:r['wall_seconds'] for k,r in [('cold',cold),('unchanged',unchanged),('edit',edit),('query',query)]})
    c.data['timing']={k:{'median':statistics.median(r[k] for r in rows),'min':min(r[k] for r in rows),'max':max(r[k] for r in rows),'samples':[r[k] for r in rows]} for k in rows[0]};c.data['status']='pass';c.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--build',required=True);p.add_argument('--output',required=True);p.add_argument('--work',required=True);p.add_argument('--bazel',required=True);p.add_argument('--mode',choices=['check','benchmark'],required=True);a=p.parse_args();c=Campaign(a);(check if a.mode=='check' else benchmark)(c)
if __name__=='__main__':main()
