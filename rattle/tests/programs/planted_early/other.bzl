# By the Rattled project. Only for a trial.
# SPDX-License-Identifier: Apache-2.0

"""In the place of what compiles a program before its proofs."""

def _other_impl(ctx):
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    real = ctx.executable._real
    ctx.actions.write(script, """#!/bin/bash
set -eu
"$0.runfiles/%s/%s" "$@"
while [ $# -gt 0 ]; do [ "$1" != --output ] || output=$2; shift; done
chmod u+w "$output"
printf x >> "$output"
""" % (ctx.workspace_name, real.short_path), is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([real]))]

other_maker = rule(
    implementation = _other_impl,
    attrs = {"_real": attr.label(cfg = "target", default = "//tests/before_proofs", executable = True)},
    executable = True,
)

def _kept_impl(ctx):
    script, old = ctx.actions.declare_file(ctx.label.name + ".sh"), ctx.executable.old
    ctx.actions.write(script, """#!/bin/bash
set -eu
while [ $# -gt 0 ]; do [ "$1" != --output ] || output=$2; shift; done
cp "$0.runfiles/%s/%s" "$output"
""" % (ctx.workspace_name, old.short_path), is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([old]))]

kept_maker = rule(
    implementation = _kept_impl,
    attrs = {"old": attr.label(cfg = "target", executable = True)},
    executable = True,
)
