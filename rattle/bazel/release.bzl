# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""One folder with what ../rattle-run reads beside the compiler: the library, most often with its proofs, and the checked logic."""

load(":logic.bzl", "LogicInfo")
load(":proofs.bzl", "ProofInfo")

def _release_impl(ctx):
    logic, folder = ctx.attr.logic[LogicInfo], ctx.actions.declare_directory(ctx.label.name)
    crates = [it[ProofInfo] for it in ctx.attr.crates]
    theorems = depset(transitive = [it.theorems for it in crates], order = "postorder").to_list()
    code = depset(transitive = [it[OutputGroupInfo].code for it in ctx.attr.crates]).to_list()
    library = code + (theorems if ctx.attr.theorems else []) + [file for it in crates for file in [it.contracts, it.passed_on]]

    # A verdict takes the crates in this order.
    names = [file.basename.removesuffix(".theorem") for file in theorems]
    copies = ["cp -L %s library" % " ".join(["$from/" + file.path for file in library])]
    copies += ["cp -L $from/%s logic.hashes" % logic.hashes.path, "cp -RL $from/%s logic.checked" % logic.checked.path]
    copies += ["cp -RL $from/%s logic/%s" % (root.dirname, name) for name, root in logic.roots.items()]
    ctx.actions.run_shell(
        command = "\n".join(["set -e", "from=$PWD", "cd " + folder.path, "mkdir library logic", "echo %s > crates" % " ".join(names)] + copies),
        inputs = depset(library + [logic.hashes, logic.checked], transitive = [logic.sources]),
        outputs = [folder],
        mnemonic = "RattleRelease",
    )
    return [DefaultInfo(files = depset([folder]))]

release = rule(
    implementation = _release_impl,
    attrs = {
        "crates": attr.label_list(doc = "The library's crates.", providers = [ProofInfo]),
        "logic": attr.label(doc = "What a verdict is stated with.", providers = [LogicInfo]),
        "theorems": attr.bool(default = True, doc = "Whether it has the theorems of these crates. Without them it proves no whole program."),
    },
)
