"""Generate a pinned diagnostic copy; original Store is never edited."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
source=ROOT/'research/native/src/slice/store.rs'; raw=source.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='a434f8ed2787cfbb6ab4611c60a67c90ffef2f9b052a5538376697f24f079ecc'
text=raw.decode('utf-8'); changes=[]
def replace(old,new):
    global text
    assert text.count(old)==1,(old,text.count(old))
    text=text.replace(old,new); changes.append({'old':old,'new':new})
replace('pub struct Store { pub db: Connection, pub reads: Cell<u64>, locks: PathBuf }',
        'pub struct Store { pub db: Connection, pub reads: Cell<u64>, locks: PathBuf, pub instrument: bool, stages: std::cell::RefCell<BTreeMap<String,(u64,u128)>> }')
replace('Ok(Self{db,locks,reads:Cell::new(0)})',
        'Ok(Self{db,locks,reads:Cell::new(0),instrument:false,stages:std::cell::RefCell::new(BTreeMap::new())})')
replace('impl Store {', '''impl Store {
    fn timed<T>(&self, name:&str, f:impl FnOnce()->T)->T {
        if !self.instrument {return f();}
        let start=Instant::now();let value=f();let ns=start.elapsed().as_nanos();
        let mut stages=self.stages.borrow_mut();let entry=stages.entry(name.into()).or_insert((0,0));
        entry.0+=1;entry.1+=ns;value
    }
    pub fn take_stages(&self)->BTreeMap<String,(u64,u128)> {std::mem::take(&mut *self.stages.borrow_mut())}
''')
for name,operation in [
    ('begin','self.db.execute_batch("BEGIN IMMEDIATE")'),
    ('commit','self.db.execute_batch("COMMIT")'),
    ('file_create','OpenOptions::new().read(true).write(true).create_new(true).open(self.locks.join(&token))'),
    ('file_lock','FileExt::try_lock_exclusive(&file)?;file.write_all(token.as_bytes())?;file.sync_all()?;'),
    ('binding','self.db.query_row("SELECT root FROM bindings WHERE context=? AND label=? AND admitted=1",params![context,label],|r|r.get(0)).optional()'),
    ('lease_insert','self.db.execute("INSERT INTO leases VALUES (?,?)",params![token,root])'),
    ('record_get','self.get(&root,"target")'),
    ('lease_delete','self.db.execute("DELETE FROM leases WHERE token=?",[&lease.token])'),
    ('file_unlock','FileExt::unlock(&lease.file)?;drop(lease.file);remove_released_lock(&self.locks.join(lease.token))?;')]:
    if name=='file_lock':
        replace(operation,'self.timed("file_lock",||FileExt::try_lock_exclusive(&file))?;self.timed("file_write",||file.write_all(token.as_bytes()))?;self.timed("file_sync",||file.sync_all())?;')
    elif name=='file_unlock':
        replace(operation,'self.timed("file_unlock",||FileExt::unlock(&lease.file))?;self.timed("file_close",||drop(lease.file));self.timed("file_unlink",||remove_released_lock(&self.locks.join(lease.token)))?;')
    else: replace(operation,f'self.timed("{name}",||{operation})')
out=HERE/'generated'; out.mkdir(exist_ok=True)
dest=out/'store.rs'; dest.write_text('// Generated diagnostic copy; see instrument.py and instrumentation.json.\n'+text,encoding='utf-8',newline='\n')
receipt={'source_sha256':hashlib.sha256(raw).hexdigest(),'generated_sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'changes':changes,'policy':'timing wrappers only; same operations, ordering, durability and return values'}
(out/'instrumentation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in receipt.items() if k!='changes'}))
