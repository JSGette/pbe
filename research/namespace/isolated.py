"""Exactly100 retained roots on a fresh10M CAS; isolate metadata sharing."""
import argparse,ctypes,json,os,sqlite3
from pathlib import Path
from nscommon import Campaign,save
from nsmodel import Audit,audit,entry
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--version',required=True);p.add_argument('--host',required=True);p.add_argument('--name',required=True);a=p.parse_args();c=Campaign(a.root,a.version,a.name,a.host);samples=[];count=10000000;path=c.out/'cas';c.ns(path,'init',quota=4<<30)
def measured(group,block,**config):
    v=c.ns(path,**config);row=c.rows[-1];samples.append(dict(group=group,count=count,block=block,row=len(c.rows)-1,native_ns=row['value']['native_ns'],rss=row['os_peak_rss_bytes_at_completion'],result=v));save(c.out/'samples.json',samples);return v
v=measured('isolated-initial',0,action='seed',count=count,head='main');roots=[v];changes={}
for i in range(99):
    key=f'f{i*1009:08}';data=f'isolated-{i}';changes[key]=data;v=measured('isolated-edit',i,action='edit',snapshot=v['snapshot'],head='main',generation=i+1,edits=[dict(path=key,data=data)]);roots.append(v)
for i,v in enumerate(roots):
    before=max(0,i-1);key=f'f{before*1009:08}';want=f'isolated-{before}' if i else '7\n';assert c.ns(path,'lookup',snapshot=v['snapshot'],key=key)['value']['entry']==entry(key,want)
    key=f'f{i*1009:08}';assert c.ns(path,'lookup',snapshot=v['snapshot'],key=key)['value']['entry']==entry(key)
proof=audit(path,roots[-1]['snapshot'],lambda i:entry(f'f{i:08}',changes.get(f'f{i:08}','7\n')));assert proof['entries']==count
reader=Audit(path);db=reader.db;assert db.execute('PRAGMA integrity_check').fetchone()==('ok',);stack=[bytes.fromhex(v['snapshot']) for v in roots];seen=set();live=0
while stack:
    key=stack.pop()
    if key in seen:continue
    seen.add(key);kind,data,refs=reader.read(key);loc=db.execute('SELECT v FROM cas_records WHERE k=?',(key,)).fetchone()[0];live+=int.from_bytes(loc[12:16],'little');stack.extend(refs)
records=db.execute('SELECT count(*) FROM cas_records').fetchone()[0];reader.close()
def allocated(file):
    if os.name!='nt':return file.stat().st_blocks*512
    from ctypes import wintypes
    class Standard(ctypes.Structure):_fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',wintypes.DWORD),('pending',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD];kernel.GetFileInformationByHandleEx.restype=wintypes.BOOL;kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
    handle=kernel.CreateFileW(str(file),0,7,None,3,128,None);assert handle!=ctypes.c_void_p(-1).value,ctypes.get_last_error()
    try:
        info=Standard();assert kernel.GetFileInformationByHandleEx(handle,1,ctypes.byref(info),ctypes.sizeof(info)),ctypes.get_last_error();assert info.end==file.stat().st_size and not info.directory;return info.allocation
    finally:assert kernel.CloseHandle(handle)
files={f.name:dict(logical=f.stat().st_size,allocated=allocated(f)) for f in path.iterdir() if f.is_file()};logical=sum(v['logical'] for v in files.values());physical=sum(v['allocated'] for v in files.values())
result=dict(status='pass',roots=len(roots),edits=99,count=count,records=records,reachable_records=len(seen),unreachable_records=records-len(seen),unique_reachable_bytes=live,files=files,owned_logical_to_live=logical/live,allocated_files_to_live=physical/live,allocation_scope='GetFileInformationByHandleEx FileStandardInfo.AllocationSize on Windows; st_blocks*512 on WSL; excludes FS-global metadata, journal, SSD write amplification and VHDX host allocation',full_stream_audit=proof)
save(c.out/'retention.json',result);save(c.out/'complete.json',dict(status='pass',samples=len(samples),calls=len(c.rows)));print(json.dumps(result),flush=True)
