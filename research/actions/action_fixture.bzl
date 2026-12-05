def _impl(ctx):
    out = ctx.actions.declare_file(ctx.label.name + ".out")
    inputs = list(ctx.files.srcs)
    for dep in ctx.attr.deps:
        inputs.extend(dep[DefaultInfo].files.to_list())
    args = ["--out", out.path]
    for source in inputs:
        args.extend(["--input", source.path])
    ctx.actions.run(
        executable = ctx.file.tool,
        arguments = args,
        inputs = inputs,
        outputs = [out],
        env = {"PBE_ACTION_FLAVOR": ctx.attr.flavor},
        use_default_shell_env = False,
        mnemonic = "PbeFixture",
    )
    return [DefaultInfo(files = depset([out]))]

fixture_action = rule(implementation = _impl, attrs = {
    "srcs": attr.label_list(allow_files = True),
    "deps": attr.label_list(),
    "flavor": attr.string(),
    "tool": attr.label(allow_single_file = True, mandatory = True),
})
