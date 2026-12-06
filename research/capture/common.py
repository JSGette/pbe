import hashlib,json,os,shutil,sqlite3,subprocess,sys,threading,time,psutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g2suite'))
from runner import Runner,OriginalRunner
MiB=1<<20
def save(path,data):Path(path).write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def ident(kind,data,refs=()):
    k=kind.encode();h=hashlib.sha256(b'PBE/native-slice/record/v1\0')
    h.update(len(k).to_bytes(8,'little')+k+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little'))
    for r in refs:h.update(r.hex().encode())
    return h.digest()
def binding(ctx,label='//:result'):
    b=label.encode();return b'B'+bytes.fromhex(ctx)+len(b).to_bytes(2,'big')+b
def oracle(shape,n,base=7):
    blob=ident('blob',f'{base}\n'.encode());plan=ident('plan',json.dumps(dict(count=n,shape=shape),separators=(',',':'),sort_keys=True).encode(),[blob]);ctx=ident('context',b'composition/v1',[plan])
    value={'chain':base+n-1,'fanout':n*base+n*(n+1)//2,'hot':(base+1)*n,'branch':17 if base%2==0 else 23,'failure':-1}[shape]
    root=ident('target',value.to_bytes(8,'little',signed=True),[ctx])
    return dict(source=blob.hex(),plan=plan.hex(),context=ctx.hex(),root=root.hex(),value=value)
def inventory(path):
    files={}
    if path.exists():
        for p in path.iterdir():
            try:files[p.name]=p.stat().st_size
            except FileNotFoundError:pass
    return dict(files=files,total=sum(files.values()))
def verify_catalog(path):
    db=sqlite3.connect(path/'index.db');assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    rows=db.execute('SELECT k,v FROM cas_records ORDER BY k').fetchall();keys={k for k,_ in rows};edges=[]
    for key,loc in rows:
        assert len(key)==32 and len(loc)==48
        gen=int.from_bytes(loc[:4],'little');off=int.from_bytes(loc[4:12],'little');length=int.from_bytes(loc[12:16],'little')
        with (path/f'pack-{gen:08}.dat').open('rb') as f:f.seek(off);v=f.read(length)
        assert hashlib.sha256(v).digest()==loc[16:] and v[:4]==b'PBC1'
        k=v[4];d=int.from_bytes(v[5:13],'little');r=int.from_bytes(v[13:17],'little');assert len(v)==17+k+d+32*r
        kind=v[17:17+k].decode();data=v[17+k:17+k+d];refs=[v[x:x+32] for x in range(17+k+d,len(v),32)]
        assert ident(kind,data,refs)==key and all(x in keys for x in refs)
        edges.extend((key+i.to_bytes(8,'big'),child) for i,child in enumerate(refs))
    assert sorted(edges)==db.execute('SELECT k,v FROM cas_edges ORDER BY k').fetchall()
    bindings=db.execute("SELECT k,v FROM cas_bindings WHERE substr(k,1,1)=x'42'").fetchall()
    assert all(len(v)==33 and v[1:] in keys for _,v in bindings)
    db.close();return dict(records=len(rows),edges=len(edges),bindings=len(bindings))
class Campaign:
    def __init__(self,base,version,name,host):
        self.base=Path(base);self.out=self.base/name;self.out.mkdir(exist_ok=False)
        self.binary=self.base/f'build-{version}'/('pbe-g2-suite.exe' if os.name=='nt' else 'pbe-g2-suite');self.runner=Runner(self.binary,self.out);self.rows=[];self.monitor=True
        harness=self.out/'harness';harness.mkdir()
        for p in HERE.iterdir():
            if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,harness/p.name)
        save(self.out/'provenance.json',dict(host=host,version=version,binary_sha256=sha(self.binary),sources={p.name:sha(p) for p in harness.iterdir()}))
    def call(self,path,action='inspect',expect=0,fault=None,op='execution',**kw):
        config=dict(op=op,action=action,path=str(path),**kw);config.setdefault('reference_put',getattr(self,'reference_put',False));samples=[];tree=[];stop=threading.Event()
        def watch():
            last=None
            while not stop.is_set():
                v=inventory(path)
                processes=[]
                for process in psutil.Process().children(recursive=True):
                    try:processes.append(dict(pid=process.pid,rss=process.memory_info().rss))
                    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
                if processes:tree.append(dict(monotonic_ns=time.perf_counter_ns(),rss=sum(p['rss'] for p in processes),processes=processes))
                if v!=last:samples.append(dict(monotonic_ns=time.perf_counter_ns(),**v));last=v
                stop.wait(.001)
        t=threading.Thread(target=watch)
        if self.monitor:t.start()
        request=config
        if len(json.dumps(config))>16000:
            path_config=self.out/f'control-{len(self.rows):06}.json'
            assert not path_config.exists();save(path_config,config)
            self.runner.log(dict(kind='control_file',path=str(path_config),sha256=sha(path_config)))
            request=dict(config_file=str(path_config))
        try:row=self.runner.call(request,expect=expect,env={'PBE_FAULT':fault} if fault else None)
        finally:
            stop.set()
            if self.monitor:t.join()
        row.update(config=config,fault=fault,length_observations=samples,process_tree_samples=tree,sampled_tree_peak_rss=max((r["rss"] for r in tree),default=None),after=inventory(path));self.rows.append(row);save(self.out/'rows.json',self.rows)
        q=json.loads((path/'quota.json').read_text())['quota'];assert all(v['total']<=q for v in samples) and row['after']['total']<=q
        return row['value']['result'] if expect==0 else row
class Interactive:
    def __init__(self,c,path,ctx):
        self.c=c;self.config=dict(op='composition',action='hold',path=str(path),context=ctx);argv=[str(c.binary),json.dumps(self.config,separators=(',',':'))]
        c.runner.log(dict(kind='interactive_start',argv=argv));self.p=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE);self.first=self.line();assert self.first['ready'],self.first
    def line(self):
        v=json.loads(OriginalRunner.line(self.c.runner,self.p,30));self.c.runner.log(dict(kind='interactive_stdout',pid=self.p.pid,value=v));return v
    def send(self,s):self.c.runner.log(dict(kind='interactive_stdin',pid=self.p.pid,text=s));self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();return self.line()
    def close(self,kill=False):
        if self.p.poll() is None:
            if kill:self.p.kill()
            else:self.send('release')
        self.p.wait(timeout=10);self.c.runner.log(dict(kind='interactive_finish',pid=self.p.pid,killed=kill,exit_code=self.p.returncode,stderr=self.p.stderr.read().decode(errors='replace')))
        if not kill:assert self.p.returncode==0
