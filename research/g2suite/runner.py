"""Reuse ACK/OS observer, adding process I/O before ACK and a long job deadline."""
import json,os,sys
from pathlib import Path
import psutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'slice'))
from measure import Runner as OriginalRunner
class Runner(OriginalRunner):
    def line(self,p,timeout=3600):
        value=super().line(p,timeout)
        self.io=psutil.Process(p.pid).io_counters()._asdict() if value else None
        return value
    def call(self,config,**kwargs):
        row=super().call([json.dumps(config,separators=(',',':'))],**kwargs)
        row['os_io']=self.io
        self.log({'kind':'io_observation','id':row['id'],'os_io':self.io,'scope':'process file I/O counters on Windows; /proc storage read/write bytes plus syscall chars on Linux; excludes filesystem journal/global device write amplification'})
        if row['value'] is None and row['stdout'].strip():row['value']=json.loads(row['stdout'])
        return row
