import hashlib,json,os,shutil,sqlite3,subprocess,sys,threading,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g2suite'))
from runner import Runner,OriginalRunner
MiB=1<<20
def save(path,data):Path(path).write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def payload(i,n=MiB):
    tail=n-16;cycle=bytes((i*37+j)%251 for j in range(251))
    return i.to_bytes(8,'little')+bytes(8)+(cycle*((tail+250)//251))[:tail]
def digest(i,n=MiB):return hashlib.sha256(payload(i,n)).hexdigest()
def inventory(path):
    values={}
    if path.exists():
        for p in path.iterdir():
            try:values[p.name]=p.stat().st_size
            except FileNotFoundError:pass
    return dict(files=values,total=sum(values.values()),packs=sum(v for k,v in values.items() if k.startswith('pack-')))
def verify_catalog(path):
    con=sqlite3.connect(path/'index.db');rows=con.execute('SELECT k,v FROM records ORDER BY k').fetchall()
    assert con.execute('PRAGMA integrity_check').fetchone()==('ok',)
    con.close();evidence=[]
    for key,loc in rows:
        i=int.from_bytes(key,'big');assert len(loc)==48
        gen=int.from_bytes(loc[:4],'little');off=int.from_bytes(loc[4:12],'little');n=int.from_bytes(loc[12:16],'little')
        with (path/f'pack-{gen:08}.dat').open('rb') as f:f.seek(off);data=f.read(n)
        assert data==payload(i,n) and hashlib.sha256(data).digest()==loc[16:]
        evidence.append(dict(id=i,generation=gen,offset=off,bytes=n,sha256=hashlib.sha256(data).hexdigest()))
    return evidence
class Campaign:
    def __init__(self,base,version,name,host):
        self.base=Path(base);self.out=self.base/name;self.out.mkdir(exist_ok=False)
        self.binary=self.base/f'build-{version}'/('pbe-g2-suite.exe' if os.name=='nt' else 'pbe-g2-suite')
        self.runner=Runner(self.binary,self.out);self.rows=[];self.host=host;self.monitor=True
        source=self.out/'harness';source.mkdir()
        for p in HERE.iterdir():
            if p.suffix in ('.py','.rs','.md'):shutil.copy2(p,source/p.name)
        save(self.out/'provenance.json',dict(host=host,version=version,binary_sha256=sha(self.binary),sources={p.name:sha(p) for p in source.iterdir()}))
    def call(self,path,action='inspect',expect=0,fault=None,**kw):
        config=dict(op='quota',action=action,path=str(path),**kw);samples=[];stop=threading.Event()
        def watch():
            last=None
            while not stop.is_set():
                v=inventory(path)
                if v!=last:samples.append(dict(monotonic_ns=time.perf_counter_ns(),**v));last=v
                stop.wait(.001)
        t=threading.Thread(target=watch)
        if self.monitor:t.start()
        try:row=self.runner.call(config,expect=expect,env={'PBE_FAULT':fault} if fault else None)
        finally:
            stop.set()
            if self.monitor:t.join()
        row['config']=config;row['fault']=fault;row['length_observations']=samples;row['after']=inventory(path)
        self.rows.append(row);save(self.out/'rows.json',self.rows)
        q=json.loads((path/'quota.json').read_text())['quota']
        assert all(v['total']<=q for v in samples) and row['after']['total']<=q,(config,samples)
        if expect==0:
            value=row['value']['result']
            if action=='put':assert value['result']['sha256']==digest(kw.get('id',0),kw.get('bytes',MiB))
            if action=='read':assert value['result']['value']['sha256']==digest(kw.get('id',0),kw.get('bytes',MiB))
            return value
        if expect==2:assert row['value']['status']=='error'
        return row
class Interactive:
    def __init__(self,c,path,action='hold',**kw):
        self.c=c;self.config=dict(op='quota',action=action,path=str(path),**kw);self.argv=[str(c.binary),json.dumps(self.config,separators=(',',':'))]
        c.runner.log(dict(kind='interactive_start',argv=self.argv));self.p=subprocess.Popen(self.argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.first=self.line();assert self.first['ready'],self.first
    def line(self):
        raw=OriginalRunner.line(self.c.runner,self.p,30);v=json.loads(raw);self.c.runner.log(dict(kind='interactive_stdout',pid=self.p.pid,value=v));return v
    def send(self,s):
        self.c.runner.log(dict(kind='interactive_stdin',pid=self.p.pid,text=s));self.p.stdin.write((s+'\n').encode());self.p.stdin.flush();return self.line()
    def close(self,kill=False,command='release'):
        t=time.perf_counter_ns();v=None
        if self.p.poll() is None:
            if kill:self.p.kill()
            else:v=self.send(command)
        self.p.wait(timeout=10);self.c.runner.log(dict(kind='interactive_finish',pid=self.p.pid,killed=kill,exit_code=self.p.returncode,stderr=self.p.stderr.read().decode(errors='replace')))
        if not kill:assert self.p.returncode==0
        return dict(value=v,elapsed_ns=time.perf_counter_ns()-t)
