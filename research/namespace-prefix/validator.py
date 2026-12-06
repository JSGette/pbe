import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--host',required=True);a=p.parse_args();base=Path(a.root);out=base/f'namespace-prefix-{a.host}-validator';out.mkdir(exist_ok=False)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
old=base/'build-n10a/source/src/namespace.rs';new=base/'build-n11a/source/src/namespace.rs';names=base/'build-n10a/source/src/source_validation.rs'
oldfn=old.read_text().split('pub fn path_valid(',1)[1].split('fn symbols(',1)[0];oldfn='pub fn path_valid('+oldfn
helper=new.read_text().split('// Private per-leaf state.',1)[1].split('fn symbols(',1)[0];helper='// Private per-leaf state.'+helper
assert helper.strip()==(HERE/'path_prefix.rs').read_text().strip()
# Visibility changes in the standalone probe only; extracted function body unchanged.
helper=helper.replace('struct PathPrefixValidator','pub struct PathPrefixValidator').replace(' fn validate(',' pub fn validate(')
namefn=names.read_text().split('fn components(',1)[0]
src=out/'probe.rs';src.write_text((HERE/'validator_probe.rs').read_text().replace('NAME_FUNCTION',namefn).replace('OLD_FUNCTION',oldfn).replace('NEW_FUNCTION',helper),encoding='utf-8',newline='\n');exe=out/('validator.exe' if os.name=='nt' else 'validator');commands=[]
def run(argv):
 start=time.perf_counter();r=subprocess.run([str(x) for x in argv],capture_output=True,encoding='utf-8');commands.append(dict(argv=[str(x) for x in argv],seconds=time.perf_counter()-start,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr));(out/'commands.json').write_text(json.dumps(commands,indent=2),encoding='utf-8',newline='\n');r.check_returncode();return r.stdout
run(['rustc','--version','--verbose']);flags=['--edition','2021','-C','opt-level=3','-C','lto=fat','-C','codegen-units=1','-C','panic=abort','-C','target-cpu=native'];run(['rustc',*flags,src,'-o',exe]);result=json.loads(run([exe]));assert result['status']=='pass'
receipt=dict(host=a.host,result=result,old_sha256=sha(old),new_sha256=sha(new),name_sha256=sha(names),probe_sha256=sha(src),binary_sha256=sha(exe),flags=flags)
(out/'complete.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt))
