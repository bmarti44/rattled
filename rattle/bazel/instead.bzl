# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""A processor's own files for a crate that others share.

The crate stays one, with one name and one folder. A processor that needs some files to differ has a package for them,
laid out as the crate is, with `files_instead`. The crate's rule names that package, as in
`arm64 = "//targets/cpu/arm64/assembler"`, and takes its files when the compiler is built for that processor.
"""

def _path(file):
    return file.short_path.removeprefix(file.owner.package + "/")

def _laid_out_impl(ctx):
    chosen = {_path(file): file for file in ctx.files.shared if _path(file).startswith(tuple(ctx.attr.folders))}
    if ctx.attr.is_other:
        chosen = {path: file for path, file in chosen.items() if path in ctx.attr.only}
    for path in ctx.attr.without:
        if path.startswith(tuple(ctx.attr.folders)) and not chosen.pop(path, None):
            fail("%s leaves out %s, which the crate doesn't have" % (ctx.label, path))
    for file in ctx.files.own:
        if _path(file) in ctx.attr.without:
            fail("%s has %s, and leaves it out" % (ctx.label, _path(file)))
        chosen[_path(file)] = file

    links = []
    for path, file in chosen.items():
        links.append(ctx.actions.declare_file(path))
        ctx.actions.symlink(output = links[-1], target_file = file)
    return [DefaultInfo(files = depset(links))]

_laid_out = rule(
    implementation = _laid_out_impl,
    attrs = {
        "folders": attr.string_list(mandatory = True),
        "is_other": attr.bool(),
        "only": attr.string_list(),
        "own": attr.label_list(allow_files = True),
        "shared": attr.label(allow_files = True, mandatory = True),
        "without": attr.string_list(),
    },
)

def _root_impl(ctx):
    return [DefaultInfo(files = depset([file for file in ctx.files.srcs if _path(file) == "src/lib.rt"]))]

_root = rule(implementation = _root_impl, attrs = {"srcs": attr.label()})

def files_instead(crate, without = [], only = None):
    """This package's files, and beside them those of the crate at other paths.

    Args:
      crate: the label of the crate.
      without: the paths in the crate's folder that this processor has no use for.
      only: the only paths there that it does have a use for, if it does the whole crate in another way.
    """
    label = native.package_relative_label(crate)
    for name, folders in {"proofs": ["proofs/"], "specs": ["specs/", "lemmas/"], "src": ["src/"]}.items():
        _laid_out(
            name = name,
            folders = folders,
            is_other = only != None,
            only = only or [],
            own = native.glob([folder + "**" for folder in folders], allow_empty = True),
            shared = label.same_package_label(label.name + "_files"),
            visibility = ["//visibility:public"],
            without = without,
        )
    _root(name = "root", srcs = ":src", visibility = ["//visibility:public"])

def with_files_instead(attributes, arm64):
    """The crate's attributes, which take the files of that package when the compiler is built for ARM64."""
    if not arm64:
        return attributes
    label, on_arm64 = native.package_relative_label(arm64), Label("//targets:arm64")
    return attributes | {
        "proofs": select({on_arm64: [label.same_package_label("proofs")], "//conditions:default": attributes["proofs"]}),
        "root": select({on_arm64: label.same_package_label("root"), "//conditions:default": attributes["root"]}),
        "specs": select({on_arm64: [label.same_package_label("specs")], "//conditions:default": attributes["specs"]}),
        "srcs": select({on_arm64: [label.same_package_label("src")], "//conditions:default": attributes["srcs"]}),
    }

# ../bootstrap/steps.sh reads a crate's `deps` as text, for x86-64: each line that begins with a label is one. So what
# only ARM64 has stays on the line of its `on_arm64(`.

def on_x86(deps):
    return select({Label("//targets:arm64"): [], "//conditions:default": deps})

def on_arm64(deps):
    return select({Label("//targets:arm64"): deps, "//conditions:default": []})
