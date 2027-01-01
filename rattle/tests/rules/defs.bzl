# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: overflow_checks_test, proved_mir_test and crate_theorem_test are new.

"""Tests of which proofs a build would run, and of AnTT's flags. They read the action graph, and build nothing."""

load("//bazel:proofs.bzl", "ProofInfo")
load("//bazel:rules.bzl", "CrateInfo")

_GraphInfo = provider(fields = {"actions": "A depset of a target's actions, and those of all the targets below it."})

def _graph_impl(target, ctx):
    below = []
    for name in dir(ctx.rule.attr):
        value = getattr(ctx.rule.attr, name)
        for it in value if type(value) == "list" else [value]:
            if type(it) == "Target" and _GraphInfo in it:
                below.append(it[_GraphInfo].actions)
    return [_GraphInfo(actions = depset(target.actions, transitive = below))]

_graph = aspect(implementation = _graph_impl, attr_aspects = ["*"])

def _needed_files(target):
    """Every file that Bazel needs to build the target."""
    makers = {file: action for action in target[_GraphInfo].actions.to_list() for file in action.outputs.to_list()}
    validations = getattr(target[OutputGroupInfo], "_validation", depset())
    pending = [target[DefaultInfo].files, target[DefaultInfo].default_runfiles.files, validations]

    needed = set()
    for _ in range(len(makers) + 1):
        found = set(depset(transitive = pending).to_list()) - needed
        needed |= found
        pending = [makers[file].inputs for file in found if file in makers]
    return needed

def _script(ctx, errors):
    """A test that prints the errors, and passes if there are none."""
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    lines = ['echo "Building %s %s."\n' % (ctx.attr.target.label, error) for error in errors]
    ctx.actions.write(script, "#!/bin/sh\n%sexit %d\n" % ("".join(lines), 1 if errors else 0), is_executable = True)
    return [DefaultInfo(executable = script)]

def _proves_test_impl(ctx):
    needed = _needed_files(ctx.attr.target)
    errors = ["doesn't prove %s" % crate.label for crate in ctx.attr.proves if crate[ProofInfo].theorem not in needed]

    # Every step of proving reads the checked logic.
    if not ctx.attr.proves and ctx.file._logic in needed:
        errors.append("runs a proof")
    return _script(ctx, errors)

_proves_test = rule(
    implementation = _proves_test_impl,
    # Bazel doesn't run a tool's validations.
    attrs = {
        "proves": attr.label_list(providers = [ProofInfo], cfg = "exec"),
        "target": attr.label(aspects = [_graph], cfg = "exec"),
        "_logic": attr.label(default = "//bazel:checked_logic", allow_single_file = True, cfg = "exec"),
    },
    test = True,
)

def proves_test(**kwargs):
    """Checks that building `target` proves the crates in `proves`, or with none, that it runs no proof."""
    _proves_test(**dict(kwargs, size = "small"))

def _overflow_checks_test_impl(ctx):
    # The aspect also sees the toolchain's own programs, which come from other repositories.
    flags = {
        action.outputs.to_list()[0].path: [flag for flag in action.argv if "overflow-checks" in flag]
        for action in ctx.attr.target[_GraphInfo].actions.to_list()
        if action.mnemonic == "Rustc" and action.outputs.to_list()[0].owner.repo_name == ctx.attr.target.label.repo_name
    }
    errors = ["compiles %s without overflow checks" % name for name, found in flags.items() if found[-1:] != ["-Coverflow-checks=on"]]
    if not [name for name in flags if "/libnum_bigint" in name]:
        errors.append("doesn't seem to compile num-bigint")
    return _script(ctx, errors)

_overflow_checks_test = rule(
    implementation = _overflow_checks_test_impl,
    attrs = {"target": attr.label(aspects = [_graph])},
    test = True,
)

def overflow_checks_test(**kwargs):
    """Checks that each Rust crate of AnTT below `target`, third-party ones included, is compiled with overflow checks."""
    _overflow_checks_test(**dict(kwargs, size = "small"))

def _proved_mir_test_impl(ctx):
    crate = ctx.attr.crate[CrateInfo]
    read = ctx.attr.target[CrateInfo].mir.to_list()

    # `docs/CHANGES.md` gives this to whoever writes a rule.
    mir = (crate.unchecked or crate).mir.to_list()
    errors = ["doesn't use %s" % file.short_path for file in mir if file not in read]
    errors += ["uses %s, which has checks" % file.short_path for file in crate.mir.to_list() if file in read and file not in mir]
    return _script(ctx, errors)

_proved_mir_test = rule(
    implementation = _proved_mir_test_impl,
    attrs = {
        "crate": attr.label(providers = [CrateInfo]),
        "target": attr.label(providers = [CrateInfo]),
    },
    test = True,
)

def proved_mir_test(**kwargs):
    """Checks that a rule can find the MIR of `crate` that its proof is about, which the proved program `target` uses."""
    _proved_mir_test(**dict(kwargs, size = "small"))

def _crate_theorem_test_impl(ctx):
    target = ctx.attr.target
    groups = target[OutputGroupInfo] if OutputGroupInfo in target else None
    asked = getattr(groups, "crate_theorem", depset()).to_list()
    theorem = "%s/%s" % (target.label.package, ctx.attr.theorem)
    right = [file.short_path for file in asked] == [theorem]
    return _script(ctx, [] if right else ["with --output_groups=crate_theorem makes %s, and not %s" % (asked or "nothing", theorem)])

_crate_theorem_test = rule(
    implementation = _crate_theorem_test_impl,
    # As above, so that the target's validations don't run.
    attrs = {
        "target": attr.label(cfg = "exec"),
        "theorem": attr.string(mandatory = True),
    },
    test = True,
)

def crate_theorem_test(**kwargs):
    """Checks that `--output_groups=crate_theorem` makes just this theorem of its package for `target`. Bazel says nothing if a target has no such group."""
    _crate_theorem_test(**dict(kwargs, size = "small"))
