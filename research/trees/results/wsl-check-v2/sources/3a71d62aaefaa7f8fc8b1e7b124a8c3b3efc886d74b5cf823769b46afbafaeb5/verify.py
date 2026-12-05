"""Offline audit of sealed contexts, semantic AC records, event order and bytes."""
import argparse,hashlib,json,statistics
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(value):return hashlib.sha256(value).hexdigest()
def encoded(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
checks=0
require_current=False
def require(value):
    global checks
    checks+=1;assert value,checks
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def audit(folder):
    c=read(folder/'campaign.json');require(c['status']=='pass');require(all(x['pass'] for x in c['assertions']))
    build_dir=(ROOT/'research'/c['build'].replace('\\','/').split('/research/',1)[1]).parent;build=read(build_dir/'build.json')
    require(sha(build_dir/'build.json')==c['build_sha256'] and build['status']=='pass')
    require(build['environment']['RUSTFLAGS']=='-C target-cpu=native')
    require(all(build[mode]==c['binaries'][mode] for mode in ('normal','probe')))
    for path,id in build['sources'].items():
        require(sha(build_dir/'sources'/id/Path(path).name)==id)
        if require_current and path.startswith('research/native/'):require(sha(ROOT/path)==id)
    for command in build['commands']:
        require(command['exit_code']==0)
        for stream in ('stdout','stderr'):require(sha(build_dir/(command['name']+'.'+stream+'.txt'))==command[stream+'_sha256'])
        if command['name'].endswith('-unit'):require(f"test result: ok. {command.get('expected_tests',3)} passed" in (build_dir/(command['name']+'.stdout.txt')).read_text())
    for path,id in c['sources'].items():require(sha(folder/'sources'/id/Path(path).name)==id)
    rows=[];children=0;kills=0;executed=0;nodes=0
    for entry in c['cases']:
        path=folder/entry['receipt'];require(sha(path)==entry['sha256']);r=read(path);rows.append(r)
        for name,id in r['files'].items():require(sha(path.parent/name)==id)
        events=[json.loads(line) for line in (path.parent/'stdout.jsonl').read_text().splitlines()];db=read(path.parent/'db.json');finished=r['finished']
        active={};ready=set();started={};reaped=set();max_active=0
        for e in events:
            if e['event']=='started':
                require(set(e['deps'])<=ready);require(e['key'] not in active.values());started[e['node']]=e['attempt']
            elif e['event']=='spawned':
                require(started[e['node']]==e['attempt']);active[e['node']]=e['key'];max_active=max(max_active,len(active));executed+=1
            elif e['event']=='reaped':
                require(e['node'] in active);active.pop(e['node']);reaped.add(e['attempt'])
            elif e['event']=='committed':
                require(e['attempt'] in reaped);ready.add(e['node'])
            elif e['event']=='cached':ready.add(e['node'])
        require(max_active<=int(r['argv'][r['argv'].index('--jobs')+1]))
        if finished:
            require(r['exit_code']==0 and not active);require(finished==events[-1] and events[-1]['event']=='finished')
            require(finished['executed']==len([e for e in events if e['event']=='spawned']))
            require(finished['cache_hits']==len([e for e in events if e['event']=='cached']))
            require(finished['max_active']==max_active and finished['materialized_output_bytes']==0)
            require(finished['local_ac']=='enabled' and finished['artifact_store']=='cas')
            if 'cas_layout' in r:require(r['cas_layout']==['blobs','control','incoming'] and not set(r['cwd_layout'])&{'out','output-base','bazel-out','bazel-bin'})
            plans={p['context']:p['data'] for p in db['plans']};sealed=json.loads(plans[r['context']]);require(digest(plans[r['context']].encode())==r['context'])
            for p in db['plans']:require(digest(p['data'].encode())==p['context'])
            results={x['key']:x for x in db['results']}
            for key,ac in results.items():
                require(digest(ac['definition'].encode())==key);require(digest(encoded([key,ac['digest']]))==ac['record_hash'])
            manifest={n['id']:n for n in sealed['plan']['nodes']}
            require(set(ready)==set(finished['nodes'])==set(r['expected']))
            for name,value in finished['nodes'].items():
                n=manifest[name];inputs=[sealed['sources'][s] for s in n['sources']]+[finished['nodes'][d]['digest'] for d in n['deps']]
                definition={'protocol':'pbe-action/v1','tool':sealed['tool'],'environment':{'PBE_ACTION_FLAVOR':n['flavor']},'inputs':[[f'{i}.in',id] for i,id in enumerate(inputs)]}
                require(digest(encoded(definition))==value['key']);require(results[value['key']]['digest']==value['digest']==r['expected'][name]);nodes+=1
                if 'node_objects' in r:
                    obj=r['node_objects'][name];require(digest(obj['bytes'].encode())==obj['sha256']==value['digest'])
                if not value['cache_hit']:require(any(x['key']==value['key'] and x['generation']==finished['generation'] and x['state']=='complete' for x in db['attempts']))
            for name,obj in r['root_objects'].items():require(digest(obj['bytes'].encode())==obj['sha256']==finished['roots'][name])
            if finished['executed']==0:require(r['cas_objects_before']==r['cas_objects_after'])
        else:require(r['exit_code']!=0 and not any(e['event']=='finished' for e in events))
        if r['intervention']:
            kills+=1;children+=len(r['intervention']['children']);require(not r['intervention']['children_still_live'])
            for marker in r['intervention'].get('markers',[]):
                local=path.parent/'markers'/Path(marker['path'].replace('\\','/')).name
                require(sha(local)==marker['sha256'] and read(local)==marker['data'])
            if r['intervention']['point']=='actions-after-output':
                require(any(x['pid']==r['intervention']['markers'][0]['data']['pid'] for x in r['intervention']['children']))
                require(r['expected']['a']+'.blob' in r['cas_objects_after'] and not reaped)
            if r['intervention']['point']=='actions-after-running':require(not any(e['event']=='spawned' for e in events))
            if r['intervention']['point'] in ('actions-before-commit','actions-after-commit'):require(len(reaped)==1)
            if r['intervention']['point'].startswith('actions-'):
                committed=1 if r['intervention']['point']=='actions-after-commit' else 0;require(len(db['results'])==committed)
                require(len([x for x in db['attempts'] if x['state']=='complete'])==committed)
    for entry in c['oracles']:
        path=folder/entry['receipt'];require(sha(path)==entry['sha256']);r=read(path);require(r['exit_code']==0)
        for name,id in r['files'].items():require(sha(path.parent/name)==id)
        for name,obj in r['outputs'].items():require(digest(obj['bytes'].encode())==obj['sha256']==r['expected'][name])
    if c['mode']=='check':
        require(len(rows)==39 and len(c['oracles'])==1 and kills==5 and children==2)
        require(next(r for r in rows if r['name']=='source-free-warm')['finished']['executed']==0)
    elif c['mode']=='integration':
        require(len(rows)==5 and len(c['oracles'])==1 and kills==0)
        require(sha(ROOT/c['legacy_v1']['receipt'])==c['legacy_v1']['sha256'])
        legacy=next(r for r in rows if r['name']=='legacy-v1-resume');require(legacy['context']==c['legacy_v1']['context'] and legacy['finished']['executed']==0)
    else:
        require(len(rows)==15 and not c['oracles'])
        for kind in ('cold','warm','edit'):
            values=[r['wall_seconds'] for r in rows if r['name'].endswith('-'+kind)];t=c['timing'][kind]
            require(t['samples']==values and t['median']==statistics.median(values) and t['min']==min(values) and t['max']==max(values))
    return {'campaign':folder.name,'cases':len(rows),'oracles':len(c['oracles']),'parent_kills':kills,'observed_children':children,'spawned_actions':executed,'verified_nodes':nodes,'campaign_sha256':sha(folder/'campaign.json'),'timing':c.get('timing')}
def main():
    global require_current
    p=argparse.ArgumentParser();p.add_argument('--campaign',action='append',required=True);p.add_argument('--output',required=True);p.add_argument('--require-current-source',action='store_true');a=p.parse_args();require_current=a.require_current_source
    result={'campaigns':[audit(Path(x)) for x in a.campaign],'audit_checks':checks,'status':'pass'};Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
if __name__=='__main__':main()
