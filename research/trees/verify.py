"""Offline reconstruction of source-tree identities, query witnesses and AC use."""
import argparse,hashlib,importlib.util,json,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
checks=0
def require(value):
    global checks
    checks+=1;assert value,checks
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(value):return hashlib.sha256(value).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
spec=importlib.util.spec_from_file_location('action_audit',ROOT/'research/actions/verify.py');action_audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(action_audit)
action_audit.require_current=True
def model_check(model):
    require(digest(encoded(model['descriptor']))==model['root'])
    for id,body in model['objects'].items():require(digest(encoded(body))==id)
    files={};directories={}
    def walk(id,prefix,depth):
        require(depth<=64);directories[prefix]=id;body=model['objects'][id];require(body['protocol']=='pbe-source-tree/v1')
        entries=body['entries'];names=[x['name'] for x in entries];require(names==sorted(names) and len({n.lower() for n in names})==len(names))
        for item in entries:
            path=(prefix+'/' if prefix else '')+item['name'];require(item['name'].isascii() and '/' not in item['name'])
            if item['kind']=='directory':require(item['executable'] is False);walk(item['digest'],path,depth+1)
            else:require(item['kind']=='file');files[path]={'digest':item['digest'],'executable':item['executable']}
    walk(model['descriptor']['tree'],'',0);require(directories==model['directories']);require(set(files)==set(model['files']))
    for name,value in files.items():require(all(model['files'][name][key]==v for key,v in value.items()))
def lookup(model,path):
    entry={'name':'','kind':'directory','digest':model['descriptor']['tree'],'executable':False};witness=[]
    for part in path.split('/') if path else []:
        require(entry['kind']=='directory');witness.append(entry['digest']);entry=next((x for x in model['objects'][entry['digest']]['entries'] if x['name']==part),None)
        if entry is None:return None,witness
    return entry,witness
def directory_order(model,id):
    result=[id]
    for entry in model['objects'][id]['entries']:
        if entry['kind']=='directory':result.extend(directory_order(model,entry['digest']))
    return result
def tree_audit(folder):
    c=read(folder/'campaign.json');require(c['status']=='pass' and all(x['pass'] for x in c['assertions']))
    build_path=ROOT/'research'/c['build'].replace('\\','/').split('/research/',1)[1];build=read(build_path);require(sha(build_path)==c['build_sha256'] and build['status']=='pass')
    require(all(build[m]==c['binaries'][m] for m in ('normal','probe')))
    for key,id in build['sources'].items():
        require(sha(build_path.parent/'sources'/id/Path(key).name)==id)
        if key.startswith('research/native/'):require(sha(ROOT/key)==id)
    for cmd in build['commands']:
        require(cmd['exit_code']==0)
        for stream in ('stdout','stderr'):require(sha(build_path.parent/(cmd['name']+'.'+stream+'.txt'))==cmd[stream+'_sha256'])
        if cmd['name'].endswith('-unit'):require(cmd['expected_tests']==6 and 'test result: ok. 6 passed' in (build_path.parent/(cmd['name']+'.stdout.txt')).read_text())
    for key,id in c['sources'].items():require(sha(folder/'sources'/id/Path(key).name)==id)
    receipts=[];models={};snapshots=queries=negative=0
    for entry in c['cases']:
        path=folder/entry['receipt'];require(sha(path)==entry['sha256']);r=read(path);receipts.append(r)
        for name,id in r['files'].items():require(sha(path.parent/name)==id)
        events=[json.loads(line) for line in (path.parent/'stdout.jsonl').read_text().splitlines()];v=r['finished']
        require(r['argv'][0] in [build[mode]['tree']['path'] for mode in ('normal','probe')])
        if r['expected']:
            model_check(r['expected']);models[r['expected']['root']]=r['expected']
        if not v:
            negative+=1;require(r['exit_code']!=0 and not any(e['event']=='tree_finished' for e in events));require(bool((path.parent/'stderr.txt').read_bytes()) or r['intervention'])
        else:
            require(r['exit_code']==0 and events[-1]==v);require(any(row['root']==v['root'] and row['record_hash']==digest(encoded([v['root'],'portable-ascii-v1'])) for row in r['registered_roots']))
            if r['operation']=='snapshot':
                snapshots+=1;model=r['expected'];require(v['root']==model['root'] and v['tree']==model['descriptor']['tree']);require(v['excludes']==model['descriptor']['excludes'])
                ids=set(model['objects'])|{x['digest'] for x in model['files'].values()};require(set(r['cas_hashes'])==ids and all(k==val for k,val in r['cas_hashes'].items()))
                stats=v['capture'];count=len(model['files'])+len(model['directories'])+1
                require(stats['new_objects']+stats['reused_objects']==count)
                for scan in (v['capture'],v['verification']):require(scan['files']==len(model['files']) and scan['directories']==len(model['directories']) and scan['entries']==len(model['files'])+len(model['directories'])-1 and scan['bytes']==sum(x['size'] for x in model['files'].values()))
                require(r['cas_layout']==['blobs','control','incoming'])
            else:queries+=1
        if r['intervention']:
            intervention=r['intervention'];marker=intervention['marker'];p=path.parent/'markers'/marker['name'];require(sha(p)==marker['sha256'] and read(p)==marker['data'])
            require(r['candidate'] is not None);committed=intervention['point']=='source-after-publish';require(any(x['root']==r['candidate']['root'] for x in r['registered_roots'])==committed)
            if intervention['operation']=='mutate':require('workspace changed between snapshot passes' in (path.parent/'stderr.txt').read_text())
    for r in receipts:
        v=r['finished']
        if not v or r['operation']=='snapshot':continue
        model=models[v['root']];op=r['operation'];path=r['path_argument']
        if op=='glob':
            expected=sorted(name for name in model['files'] if name.endswith('.txt')) if path=='**/*.txt' else ['src/a.txt'] if path=='src/?.txt' else []
            require(v['paths']==expected);require(v['witness']==directory_order(model,model['descriptor']['tree']))
        else:
            entry,witness=lookup(model,path);require(v['witness']==witness)
            if op=='stat':require(v['entry']==entry and v['missing']==(entry is None))
            elif op=='list':require(v['entries']==model['objects'][entry['digest']]['entries'] and v['directory']==entry['digest'])
            elif op=='read':require(digest(bytes.fromhex(v['hex']))==v['digest']==model['files'][path]['digest'] and v['size']==model['files'][path]['size'])
    for capability in c['capabilities']:
        if 'creation_receipt' in capability:require(sha(folder/capability['creation_receipt'])==capability['sha256'])
    integration=None
    if c['mode']=='check':
        require(len(receipts) in (60,61));require(len([r for r in receipts if r['intervention']])==3)
        require(sha(folder/c['integration']['campaign'])==c['integration']['sha256']);integration=action_audit.audit(folder/'integration')
        for entry in read(folder/'integration/campaign.json')['cases']:
            p=folder/'integration'/entry['receipt'];r=read(p);db=read(p.parent/'db.json');sealed=json.loads(next(x['data'] for x in db['plans'] if x['context']==r['context']))
            if r['name']=='legacy-v1-resume':require(sealed['protocol']=='pbe-action-plan/v1' and 'source_tree' not in sealed)
            else:
                model=models[sealed['source_tree']];require(sealed['protocol']=='pbe-action-plan/v2')
                for name,id in sealed['sources'].items():require(model['files'][name]['digest']==id)
                require(sealed['tool'] in [v['digest'] for name,v in model['files'].items() if name in ('tool','tool.exe')])
    else:
        require(len(receipts)==20 and snapshots==15 and queries==5 and negative==0)
        for kind in ('cold','unchanged','edit','query'):
            values=[r['wall_seconds'] for r in receipts if r['name'].endswith('-'+kind)];t=c['timing'][kind];require(t['samples']==values and t['median']==statistics.median(values) and t['min']==min(values) and t['max']==max(values))
        for r in receipts:
            if r['operation']=='snapshot':require(r['finished']['capture']['new_objects']==(1023 if r['name'].endswith('-cold') else 0 if r['name'].endswith('-unchanged') else 4))
    return {'campaign':folder.name,'cases':len(receipts),'snapshots':snapshots,'queries':queries,'negative_or_killed':negative,'capabilities':c['capabilities'],'campaign_sha256':sha(folder/'campaign.json'),'baseline_root':next((r['finished']['root'] for r in receipts if r['name']=='base'),None),'integration':integration,'timing':c.get('timing')}
def main():
    p=argparse.ArgumentParser();p.add_argument('--campaign',action='append',required=True);p.add_argument('--regression',action='append',default=[]);p.add_argument('--output',required=True);a=p.parse_args()
    campaigns=[tree_audit(Path(x)) for x in a.campaign];regressions=[action_audit.audit(Path(x)) for x in a.regression]
    roots=[c['baseline_root'] for c in campaigns if c['baseline_root']];require(len(set(roots))<=1)
    result={'status':'pass','tree_checks':checks,'action_checks':action_audit.checks,'total_checks':checks+action_audit.checks,'campaigns':campaigns,'regressions':regressions};Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
if __name__=='__main__':main()
