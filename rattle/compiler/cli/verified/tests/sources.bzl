# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: where that is possible, the script runs while the program is still being proved, and the test
# then compares what it ran with the proved program.

"""A test that is given a program and all of its sources."""

load("//bazel:rules.bzl", "VerdictInfo")
load("//tests:defs.bzl", "compile_early")

# Bazel ends a test that takes too long, and no other step. So the one that runs the script has the limit that its test has as an
# `eternal` one in .bazelrc, and then the time that Bazel gives a test to end by itself. Both are in seconds.
_LIMIT, _GRACE = 14400, 15

_SourcesInfo = provider(
    doc = "A crate and all the crates below it.",
    fields = {
        "files": "A depset of their source Files.",
        "words": "A depset with NAME=ROOT,DEPENDENCY.. for each, with dependencies first.",
    },
)

def _gather_impl(target, ctx):
    deps = ctx.rule.attr.deps
    word = ",".join(["%s=%s" % (target.label.name, ctx.rule.file.root.short_path)] + [dep.label.name for dep in deps])
    return _SourcesInfo(
        files = depset([ctx.rule.file.root] + ctx.rule.files.srcs, transitive = [dep[_SourcesInfo].files for dep in deps]),
        words = depset([word], transitive = [dep[_SourcesInfo].words for dep in deps], order = "postorder"),
    )

_gather = aspect(implementation = _gather_impl, attr_aspects = ["deps"])

def _run_on_sources(ctx, program):
    """The script with its names filled in, and all that it reads."""
    info = ctx.attr.program[_SourcesInfo]
    crates, paths, script = [ctx.actions.declare_file(ctx.label.name + it) for it in [".crates", ".paths", ".sh"]]
    ctx.actions.write(crates, "\n".join(info.words.to_list()) + "\n")
    ctx.actions.write(paths, "\n".join([it.short_path for it in info.files.to_list()]) + "\n")

    names = {"{crates}": crates.short_path, "{paths}": paths.short_path, "{program}": program.short_path}
    ctx.actions.expand_template(template = ctx.file.script, output = script, substitutions = names, is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([crates, paths, program], transitive_files = info.files))]

def _early_impl(ctx):
    return _run_on_sources(ctx, compile_early(ctx, ctx.attr.program[VerdictInfo]))

def _with_sources_impl(ctx):
    program = ctx.executable.program
    if not ctx.attr.early:
        return _run_on_sources(ctx, program)

    # A step can run while others prove the program, and a test can't. It hands on the file that it ran, and only if all went well.
    # It reserves no memory and no processor. Otherwise Bazel would begin none of the proofs that want all processors or most of the
    # memory before this one ends.
    ran, script = ctx.actions.declare_file(ctx.label.name + ".ran"), ctx.executable.early
    ctx.actions.run_shell(
        command = 'ran=$PWD/$2 script=$PWD/$1 && cd "$script.runfiles/$3" && exec nice timeout --kill-after=$5 $4 "$script" "$ran"',
        arguments = [script.path, ran.path, ctx.workspace_name, str(_LIMIT), str(_GRACE)],
        tools = [ctx.attr.early[DefaultInfo].files_to_run],
        outputs = [ran],
        execution_requirements = {"resources:cpu:0": "", "resources:memory:0": ""},
        mnemonic = "RattleRunEarly",
        progress_message = "Running the script of %{label} before its program is proved",
    )
    same = ctx.actions.declare_file(ctx.label.name + ".sh")
    names = {"{ran}": ran.short_path, "{program}": program.short_path}
    ctx.actions.expand_template(template = ctx.file._same, output = same, substitutions = names, is_executable = True)
    return [DefaultInfo(executable = same, runfiles = ctx.runfiles([ran, program]))]

_ATTRIBUTES = {
    "program": attr.label(aspects = [_gather], cfg = "target", executable = True, mandatory = True),
    "script": attr.label(allow_single_file = True, mandatory = True),
}

_early = rule(
    implementation = _early_impl,
    attrs = _ATTRIBUTES | {"before_proofs": attr.label(cfg = "target", default = "//tests/before_proofs", executable = True)},
    executable = True,
)

_with_sources_test = rule(
    implementation = _with_sources_impl,
    attrs = _ATTRIBUTES | {
        "early": attr.label(cfg = "target", executable = True),
        "_same": attr.label(allow_single_file = True, default = ":same_program.sh"),
    },
    test = True,
)

def with_sources_test(name, program, script, **kwargs):
    """Runs the script, in which {crates} names a list of the arguments of `verified mir`, {paths} one of the source files, and
    {program} the program.

    For x86-64 Linux the program is compiled once more, before anything is proved, and NAME_early runs the script with that one.
    The test passes only if that went well and the file that ran has every byte of the one with the verdict. Without a verdict
    there is none to compare with, and then the test can't be built. Another target's proved programs aren't compiled the way
    that the early ones are, so there the test itself runs the script, with the proved one.
    The script gets the name of a file, and ends by leaving the program there that it ran. In a test it gets none.
    """
    _early(name = name + "_early", program = program, script = script, tags = ["manual"])
    early = select({Label("//targets:x86_64_linux"): name + "_early", "//conditions:default": None})
    _with_sources_test(name = name, early = early, program = program, script = script, **kwargs)
