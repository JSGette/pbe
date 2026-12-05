"""Package metadata from the actual pinned candidate, separate from old M0 ledger."""
import hashlib,json,os,subprocess
from pathlib import Path
HERE=Path(__file__).parent;base=Path('E:/pbe-m0-20261205/g2suite');manifest=base/'build-v9/source/Cargo.toml'
env=dict(os.environ,CARGO_HOME=str(base/'cargo'));argv=['cargo','metadata','--offline','--locked','--format-version','1','--manifest-path',str(manifest)]
r=subprocess.run(argv,env=env,capture_output=True,text=True,encoding='utf-8');r.check_returncode();data=json.loads(r.stdout);features={n['id']:n['features'] for n in data['resolve']['nodes']}
packages=[dict(name=p['name'],version=p['version'],license=p['license'],source=p['source'],features=features.get(p['id'],[])) for p in data['packages']]
record={'argv':argv,'exit_code':r.returncode,'stderr':r.stderr,'cargo_lock_sha256':hashlib.sha256(manifest.with_name('Cargo.lock').read_bytes()).hexdigest(),'packages':packages,'scope':'declared package license/features from locked Cargo metadata; includes target-specific closure, not linked-size or legal clearance','decision':{'rusqlite':'retain reference','rocksdb':'retain measured alternative; no default switch','sha2':'retain canonical integrity primitive','fs2':'retain coarse local lifetime probe; production lifetime integration open','bindgen-runtime':'build-time dependency only'},'build_tooling':{'libclang':'18.1.1','rustc':'1.94.0','c_compiler':'MSVC / GCC13; exact build output in archives'}}
(HERE/'dependencies.json').write_text(json.dumps(record,indent=2),encoding='utf-8');print(json.dumps({'packages':len(packages),'lock_sha256':record['cargo_lock_sha256']}))
