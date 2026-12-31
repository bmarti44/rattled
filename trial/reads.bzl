# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""All that the theorem steps of some crates read, and no theorem.

It takes the list from each step itself, so a build makes the same files by the same steps as before that theorem. ../bazel/made.bzl
can't do this for a crate of the compiler: it also links the crate's files with checks, which no proof reads. Such a crate
doesn't compile with checks, since only its proof shows that its impls keep what their traits promise.
"""

_ReadInfo = provider(fields = ["files"])

def _reads_impl(target, ctx):
    found = [action.inputs for action in target.actions if action.mnemonic == "RattleTheorem"]
    if len(found) != 1:
        fail("%s has %d theorem steps" % (ctx.label, len(found)))
    return [_ReadInfo(files = found[0])]

_reads = aspect(implementation = _reads_impl)

def _read_by_theorems_impl(ctx):
    return [DefaultInfo(files = depset(transitive = [crate[_ReadInfo].files for crate in ctx.attr.crates]))]

read_by_theorems = rule(
    implementation = _read_by_theorems_impl,
    attrs = {"crates": attr.label_list(aspects = [_reads])},
)
