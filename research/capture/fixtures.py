from common import *
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def tree_oracle(path):
    entries=[];refs=[]
    for p in sorted(path.iterdir(),key=lambda p:p.name):
        if p.is_dir():kind='directory';id_=tree_oracle(p);execute=False
        else:kind='file';id_=ident('blob',p.read_bytes());execute=os.name!='nt' and bool(p.stat().st_mode&0o111)
        entries.append(dict(name=p.name,kind=kind,id=id_.hex(),executable=execute));refs.append(id_)
    return ident('directory',canonical(entries),refs)
def snapshot_oracle(path):return ident('snapshot',b'portable-ascii-cas/v1;two-scans',[tree_oracle(path)]).hex()
def fixture(c,name,n=4,q=128,duplicate=False):
    base=c.out/name;base.mkdir();workspace=base/'workspace';workspace.mkdir();(workspace/'inputs').mkdir();(workspace/'empty').mkdir();nodes=[]
    for i in range(n):
        (workspace/'inputs'/f'f{i}').write_bytes((f'source-{i}\n'*4).encode())
        nodes.append(dict(id=f'n{i}',sources=[f'inputs/f{0 if duplicate else i}'],deps=[],flavor='same' if duplicate else f'leaf-{i}'))
    (workspace/'unused').write_bytes(b'unobserved\n')
    nodes+=[dict(id='root',sources=[],deps=[f'n{i}' for i in range(n)],flavor='root'),dict(id='unreachable',sources=['unused'],deps=[],flavor='__fail__')]
    plan=dict(nodes=nodes,roots=['root']);(workspace/'plan.json').write_bytes(canonical(plan));store=base/'cas';c.call(store,'init',quota=q*MiB);return store,workspace,plan
def seal(c,store,workspace,plan=None):
    snapshot=snapshot_oracle(workspace);v=c.call(store,'capture',workspace=str(workspace))['result'];assert v['snapshot']==snapshot
    ctx=c.call(store,'seal',snapshot=snapshot)['result']['context'];plan=plan or json.loads((workspace/'plan.json').read_bytes())
    runtime=ident('runtime',canonical(dict(protocol='builtin/pbe-action-tool/v1',sha256=sha(c.binary))))
    assert ctx==ident('exec-context',canonical(plan),[bytes.fromhex(snapshot),runtime]).hex()
    sources={str(p.relative_to(workspace)).replace('\\','/'):p.read_bytes() for p in workspace.rglob('*') if p.is_file()}
    return dict(snapshot=snapshot,context=ctx,runtime=runtime.hex(),plan=plan,sources={k:v.hex() for k,v in sources.items()})
def expected(o):
    nodes={n['id']:n for n in o['plan']['nodes']};done={};keys={}
    def run(id_):
        if id_ in done:return done[id_]
        n=nodes[id_];inputs=[bytes.fromhex(o['sources'][p]) for p in n['sources']]+[run(d) for d in n['deps']];flavor=n['flavor'].encode()
        h=hashlib.sha256(b'PBE-action-tool/v1\0'+len(flavor).to_bytes(8,'little')+flavor)
        for b in inputs:h.update(len(b).to_bytes(8,'little')+hashlib.sha256(b).hexdigest().encode())
        done[id_]=(h.hexdigest()+'\n').encode();refs=[bytes.fromhex(o['runtime'])]+[ident('blob',b) for b in inputs]
        keys[id_]=ident('action',canonical(dict(protocol='pbe-action-tool/v1',flavor=n['flavor'])),refs).hex();return done[id_]
    roots={id_:ident('blob',run(id_)).hex() for id_ in o['plan']['roots']};return roots,done,keys
def verify_build(c,path,o,v):
    roots,outputs,keys=expected(o);assert v['roots']==roots
    for e in v.get('events',[]):
        if e['event'] in ['spawned','cached','committed']:assert e['key']==keys[e['node']]
    for name,id_ in roots.items():assert c.call(path,'read-output',artifact=id_)['result']['bytes'].encode()==outputs[name]
    exact=c.call(path,'exact',context=o['context'])['result'];assert exact['roots']==roots and not exact['scheduler_entered'] and set(exact['sql_access'])=={'cas_records','cas_bindings'}
    ctx=bytes.fromhex(o['context']);target=ident('exec-target',canonical(dict(roots=roots)),[ctx]+[bytes.fromhex(roots[k]) for k in sorted(roots)]).hex();assert exact['target']==target
    return verify_catalog(path)
class Probe:
    def __init__(self,c,path,action,**kw):
        self.c=c;config=dict(op='execution',path=str(path),action=action,**kw);argv=[str(c.binary),json.dumps(config,separators=(',',':'))];c.runner.log(dict(kind='probe_start',argv=argv));self.p=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);self.first=self.line();assert self.first['ready'],self.first
    def line(self):
        v=json.loads(OriginalRunner.line(self.c.runner,self.p,30));self.c.runner.log(dict(kind='probe_stdout',pid=self.p.pid,value=v));return v
    def finish(self,kill=False,expect=0):
        if kill:self.p.kill();v=None
        else:self.p.stdin.write(b'continue\n');self.p.stdin.flush();v=self.line()
        self.p.wait(timeout=10);self.c.runner.log(dict(kind='probe_finish',pid=self.p.pid,killed=kill,exit_code=self.p.returncode,stderr=self.p.stderr.read().decode(errors='replace')))
        if not kill:assert self.p.returncode==expect
        return v
def quarantine(c,path):
    target=path.with_name(path.name+'-quarantined');assert path.resolve().is_relative_to(c.out.resolve()) and not target.exists();c.runner.log(dict(kind='quarantine_workspace',source=str(path),target=str(target)));path.rename(target)
