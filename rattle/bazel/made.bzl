# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Links to what a build makes of some crates, all in one folder, for a script that proves other crates with them.

A crate `core` has core.interface, core.codegen-interface and core.contracts with the files beside it, as the steps of those
names write them. With `theorems` it also has core.theorem, core.contracts.records and what antt checked for the contracts and
the theorem, so that a script can go on from there with an edited crate. The script then waits for the whole proof,
including the separate type check of a sliced crate.
"""

load(":proofs.bzl", "ProofInfo")
load(":rules.bzl", "CrateInfo")

def _made_impl(ctx):
    links = []

    def link(name, file):
        declare = ctx.actions.declare_directory if file.is_directory else ctx.actions.declare_file
        output = declare("%s/%s" % (ctx.label.name, name))
        ctx.actions.symlink(output = output, target_file = file)
        links.append(output)

    for crate in ctx.attr.crates:
        proof, name = crate[ProofInfo], crate.label.name
        link(name + ".interface", crate[CrateInfo].interface)
        link(name + ".codegen-interface", crate[CrateInfo].codegen_interface)
        link(name + ".contracts", proof.contracts)
        link(name + ".contracts.below", proof.passed_on)
        found = proof.layouts.to_list()
        if ctx.attr.theorems:
            found += proof.theorems.to_list() + proof.all_records.to_list() + proof.all_caches.to_list()
            if proof.is_sliced:
                found.append(proof.theorem)
        for file in found:
            if file.owner == crate.label:
                link(file.basename, file)
    return [DefaultInfo(files = depset(links))]

made = rule(
    implementation = _made_impl,
    attrs = {
        "crates": attr.label_list(providers = [CrateInfo, ProofInfo]),
        "theorems": attr.bool(),
    },
)
