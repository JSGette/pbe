from fixtures import *
import copy

def model_from_workspace(w):
    result = {}
    for p in w.rglob('*'):
        name = p.relative_to(w).as_posix()
        result[name] = dict(kind='directory') if p.is_dir() else dict(kind='file', data_hex=p.read_bytes().hex(), executable=os.name != 'nt' and bool(p.stat().st_mode & 0o111))
    return result

def model_tree(model, prefix=''):
    entries, refs = [], []
    for path, v in sorted(model.items()):
        if not path.startswith(prefix):
            continue
        name = path[len(prefix):]
        if '/' in name:
            continue
        if v['kind'] == 'directory':
            id_ = model_tree(model, path + '/')
        else:
            id_ = ident('blob', bytes.fromhex(v['data_hex']))
        entries.append(dict(name=name, kind=v['kind'], id=id_.hex(), executable=v.get('executable', False)))
        refs.append(id_)
    return ident('directory', canonical(entries), refs)

def model_snapshot(model):
    return ident('snapshot', b'portable-ascii-cas/v2', [model_tree(model)]).hex()

def apply_model(model, ops):
    model = copy.deepcopy(model)
    for op in ops:
        name = op['path']
        if op['op'] == 'put':
            model[name] = dict(kind='file', data_hex=op['data_hex'], executable=op['executable'])
        elif op['op'] == 'mkdir':
            model[name] = dict(kind='directory')
        elif op['op'] == 'mode':
            model[name]['executable'] = op['executable']
        elif op['op'] == 'remove':
            model = {k:v for k,v in model.items() if k != name and not k.startswith(name + '/')}
        elif op['op'] == 'rename':
            moved = {op['to'] + k[len(name):]:v for k,v in model.items() if k == name or k.startswith(name + '/')}
            model = {k:v for k,v in model.items() if k != name and not k.startswith(name + '/')}
            model.update(moved)
        else:
            raise AssertionError(op)
    return model

def write_op(path, data, executable=False):
    return dict(op='put', path=path, data_hex=data.hex(), executable=executable)

def ingress(c, name, count=16, size=1024, batch=64, quota=512):
    base = c.out / name
    base.mkdir()
    w, store = base / 'workspace', base / 'cas'
    w.mkdir()
    for i in range(count):
        folder = w / f'd{i//32}'
        folder.mkdir(exist_ok=True)
        (folder / f'f{i}').write_bytes((i.to_bytes(4, 'little') * ((size+3)//4))[:size])
    model = model_from_workspace(w)
    c.call(store, 'init', quota=quota*MiB)
    v = c.call(store, 'capture', workspace=str(w), snapshot_format='v2', batch_records=batch)['result']
    assert v['snapshot'] == model_snapshot(model)
    return store, w, model, v

def new_head(c, store, snapshot, name='main'):
    return c.call(store, 'source-head', head=name, snapshot=snapshot)['result']

def edit_model(c, store, head, model, ops, name='main'):
    expected_model = apply_model(model, ops)
    v = c.call(store, 'source-edit', head=name, base=head['snapshot'], generation=head['generation'], edits=ops)['result']
    assert v['snapshot'] == model_snapshot(expected_model)
    assert v['generation'] == head['generation'] + 1 and v['workspace_reads'] == 0 and v['publish_calls'] == 1
    return v, expected_model

def read_model(c, store, snapshot, model):
    for name, value in model.items():
        v = c.call(store, 'query', snapshot=snapshot, name=name)['result']
        assert v['kind'] == ('blob' if value['kind'] == 'file' else 'directory')
        if value['kind'] == 'file':
            assert v['id'] == ident('blob', bytes.fromhex(value['data_hex'])).hex()
    verify_catalog(store)
