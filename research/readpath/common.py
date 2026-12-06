import hashlib,json,sqlite3,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g2suite'))
from runner import Runner, OriginalRunner
def line(r,proc,timeout=30):
    # Interactive final replies do not wait for ACK. Never query /proc after exit.
    return OriginalRunner.line(r,proc,timeout=timeout)

def chunk(i):
    n=(1<<20)-16;cycle=bytes((i*37+j)%251 for j in range(251))
    return i.to_bytes(8,'little')+bytes(8)+(cycle*((n+250)//251))[:n]
def identity(kind,data,refs):
    b=kind.encode();return hashlib.sha256(b'PBE/native-slice/record/v1\0'+len(b).to_bytes(8,'little')+b+len(data).to_bytes(8,'little')+data+len(refs).to_bytes(8,'little')+b''.join(r.encode() for r in refs)).hexdigest()
def oracle(count):
    ids=[identity('blob',chunk(i),[]) for i in range(count)]
    data=json.dumps(dict(type='chunks-v1',chunks=ids,chunk_bytes=1<<20),sort_keys=True,separators=(',',':')).encode()
    return identity('target',data,ids),ids
def digest(indices):
    h=hashlib.sha256()
    for i in indices:h.update(chunk(i))
    return h.hexdigest()
def save(path,data):path.write_text(json.dumps(data,indent=2),encoding='utf-8',newline='\n')
def seed(r,path,count=2):
    con=sqlite3.connect(path);con.execute('CREATE TABLE records(id TEXT PRIMARY KEY NOT NULL,kind TEXT NOT NULL,data BLOB NOT NULL,refs BLOB NOT NULL)');con.commit();con.close()
    v=r.call(dict(op='p04',action='seed',path=str(path),count=count))['value']['result']
    root,ids=oracle(count);assert v['root']==root and v['chunks']==ids
    r.call(dict(op='readpath',action='init',path=str(path)));return root,ids
def call(r,path,action='read',expect=0,**kw):return r.call(dict(op='readpath',action=action,path=str(path),**kw),expect=expect)
def sql(r,path,query,params=()):
    con=sqlite3.connect(path);rows=con.execute(query,params).fetchall();con.commit();con.close()
    r.log({'kind':'fixture_sql','path':str(path),'sql':query,'parameter_hashes':[hashlib.sha256(v if isinstance(v,bytes) else str(v).encode()).hexdigest() for v in params]});return rows
class Holder:
    def __init__(self,r,binary,path,mode='epoch',indices=(0,)):
        self.r=r;self.argv=[binary,json.dumps(dict(op='readpath',action='hold',path=str(path),mode=mode,indices=list(indices)),separators=(',',':'))]
        r.log({'kind':'holder_start','argv':self.argv});self.p=subprocess.Popen(self.argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.first=json.loads(line(r,self.p));r.log({'kind':'holder_first','pid':self.p.pid,'value':self.first})
        self.ready=self.first.get('ready',False)
    def send(self,text):
        self.r.log({'kind':'holder_stdin','pid':self.p.pid,'text':text});self.p.stdin.write((text+'\n').encode());self.p.stdin.flush()
        value=json.loads(line(self.r,self.p));self.r.log({'kind':'holder_stdout','pid':self.p.pid,'value':value});return value
    def close(self,kill=False):
        if self.p.poll() is None:
            if kill:self.p.kill()
            else:
                v=self.send('release');assert v['status']=='pass'
        self.p.wait(timeout=10);self.r.log({'kind':'holder_finish','pid':self.p.pid,'killed':kill,'exit_code':self.p.returncode,'stderr':self.p.stderr.read().decode(errors='replace')})
        if not kill:assert self.p.returncode==0
