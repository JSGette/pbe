def _label(label):
    value = str(label)
    return value[2:] if value.startswith("@@//") else value

def _artifact(file):
    return {"path": file.short_path, "owner": _label(file.owner), "source": file.is_source}

def _impl(target, ctx):
    if ctx.rule.kind != "filegroup":
        fail("slice oracle only admits real native.filegroup")
    info = target[DefaultInfo]
    result = {
        "label": _label(target.label),
        "files": [_artifact(f) for f in info.files.to_list()],
        "default_runfiles": [_artifact(f) for f in info.default_runfiles.files.to_list()],
        "data_runfiles": [_artifact(f) for f in info.data_runfiles.files.to_list()],
        "executable": _artifact(info.files_to_run.executable) if info.files_to_run.executable else None,
        "workspace_name": ctx.workspace_name,
    }
    out = ctx.actions.declare_file(ctx.label.name + ".slice-oracle.json")
    ctx.actions.write(out, json.encode(result))
    return [OutputGroupInfo(slice_oracle = depset([out]))]

export = aspect(implementation = _impl)
