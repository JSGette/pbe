import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=base/f'namespace-decode-{a.host}-validator';out.mkdir(exist_ok=False)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
old=base/'build-n9a/source/src/source_validation.rs';new=base/'build-n10a/source/src/source_validation.rs'
oldfn=old.read_text().split('fn components(',1)[0];newfn=new.read_text().split('fn components(',1)[0]
assert newfn.strip()==(HERE/'name_validator.rs').read_text().strip()
src=out/'probe.rs';src.write_text('mod old{'+oldfn+'}\nmod new{'+newfn+'}\n'+(HERE/'validator_probe.rs').read_text(),encoding='utf-8',newline='\n');exe=out/('validator.exe' if os.name=='nt' else 'validator');commands=[]
def run(argv):
    start=time.perf_counter();r=subprocess.run([str(x) for x in argv],capture_output=True,encoding='utf-8');commands.append(dict(argv=[str(x) for x in argv],seconds=time.perf_counter()-start,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr));(out/'commands.json').write_text(json.dumps(commands,indent=2),encoding='utf-8',newline='\n');r.check_returncode();return r.stdout
run(['rustc','--version','--verbose']);flags=['--edition','2021','-C','opt-level=3','-C','lto=fat','-C','codegen-units=1','-C','panic=abort','-C','target-cpu=native'];run(['rustc',*flags,src,'-o',exe]);result=json.loads(run([exe]));assert result['status']=='pass' and result['new_allocations']==0
receipt=dict(host=a.host,result=result,old_sha256=sha(old),new_sha256=sha(new),probe_sha256=sha(src),binary_sha256=sha(exe),flags=flags)
(out/'complete.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt))
