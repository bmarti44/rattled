# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Times each crate's mir and bodies steps with the new check and without, in turn, on one machine."""

load("//bazel:malloc.bzl", "MALLOC_TUNING")

_Steps = provider(fields = ["argv", "inputs"])

def _collect_impl(target, ctx):
    found = {}
    for action in target.actions:
        if action.mnemonic in ("RattleMir", "RattleBodies"):
            found.setdefault(action.mnemonic, action)
    if len(found) != 2:
        fail("steps missing: %s" % target.label)
    steps = [(name, action.argv) for name, action in found.items()]
    return [_Steps(argv = steps, inputs = depset(transitive = [action.inputs for action in found.values()]))]

_collect = aspect(implementation = _collect_impl)

def _timed_impl(ctx):
    out = ctx.actions.declare_file(ctx.label.name + ".txt")
    lines = ["set -eu", "TIMEFORMAT='%U %S %R'", "out=$1", ": > $out", "w=$(mktemp -d)"]
    for name, words in [("%s-%s" % (crate.label.name, step), argv) for crate in ctx.attr.crates for step, argv in crate[_Steps].argv]:
        words = [words[i] if i == 0 or words[i - 1] not in ("--output", "--codegen-output", "--export-output") else "$w/o." + words[i].split(".")[-1] for i in range(len(words))]
        words = [words[i] if i == 0 or words[i - 1] != "--threads" else "1" for i in range(len(words))]
        call = " ".join(["\"%s\"" % word for word in words])
        lines += [
            "for n in $(seq %d); do" % ctx.attr.times,
            "  { time %s; } 2> $w/on || { head -c 1500 $w/on; echo; echo ZZ-CALL %s | head -c 1500; exit 1; }" % (call, call.replace("\"", "")),
            "  { time ZZ_SKIP=1 %s; } 2> $w/off || { head -c 1500 $w/off; exit 1; }" % call,
            "  echo ZZ %s on $(tail -1 $w/on) off $(tail -1 $w/off) | tee -a $out" % name,
            "  { time ZZ_SKIP=1 %s; } 2> $w/off || { head -c 1500 $w/off; exit 1; }" % call,
            "  { time %s; } 2> $w/on || { head -c 1500 $w/on; echo; echo ZZ-CALL %s | head -c 1500; exit 1; }" % (call, call.replace("\"", "")),
            "  echo ZZ %s on $(tail -1 $w/on) off $(tail -1 $w/off) | tee -a $out" % name,
            "done",
        ]
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, "\n".join(lines) + "\n")
    ctx.actions.run(
        executable = "/bin/bash",
        arguments = [script.path, out.path],
        inputs = depset([script], transitive = [crate[_Steps].inputs for crate in ctx.attr.crates]),
        tools = [ctx.attr._rattle[DefaultInfo].files_to_run],
        outputs = [out],
        env = MALLOC_TUNING,
        mnemonic = "ZzTime",
        execution_requirements = {"cpu:4": "", "no-cache": ""},
    )
    return [DefaultInfo(files = depset([out]))]

timed = rule(
    implementation = _timed_impl,
    attrs = {
        "crates": attr.label_list(aspects = [_collect]),
        "times": attr.int(default = 10),
        "_rattle": attr.label(default = "//bazel:rattle", executable = True, cfg = "target"),
    },
)
