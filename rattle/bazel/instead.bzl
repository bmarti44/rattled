# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""A processor's or a system's own files for a crate that others share.

The crate stays one, with one name and one folder. A processor or a system that needs some files to differ has a
package for them, laid out as the crate is, with `files_instead`. The crate's rule names that package, as in
`arm64 = "//targets/cpu/arm64/assembler"` or `macos = "//targets/os/macos/std"`, and takes its files when the compiler is
built for that.
"""

def _path(file):
    # A rule's own output can't lie where the crate's file will, so it lies in `generated/`.
    return file.short_path.removeprefix(file.owner.package + "/").removeprefix("generated/")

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
        if _path(file).startswith(tuple(ctx.attr.folders)):
            chosen[_path(file)] = file
    for file in ctx.files.choice:
        if _path(file) in chosen:
            chosen[_path(file)] = file
        elif _path(file).startswith(tuple(ctx.attr.folders)):
            fail("%s has no %s to be replaced" % (ctx.label, _path(file)))

    links = []
    for path, file in chosen.items():
        links.append(ctx.actions.declare_file(path))
        ctx.actions.symlink(output = links[-1], target_file = file)
    return [DefaultInfo(files = depset(links))]

_laid_out = rule(
    implementation = _laid_out_impl,
    attrs = {
        "choice": attr.label_list(allow_files = True),
        "folders": attr.string_list(mandatory = True),
        "is_other": attr.bool(),
        "only": attr.string_list(),
        "own": attr.label_list(allow_files = True),
        "shared": attr.label(allow_files = True, mandatory = True),
        "without": attr.string_list(),
    },
)

def _root_impl(ctx):
    return [DefaultInfo(files = depset([file for file in ctx.files.srcs if _path(file) in ["src/lib.rt", "src/main.rt"]]))]

_root = rule(implementation = _root_impl, attrs = {"srcs": attr.label()})

def files_instead(crate, over = None, without = [], only = None, choice = [], generated = []):
    """This package's files, and beside them those of the crate at other paths.

    Args:
      crate: the label of the crate.
      over: another package with `files_instead` for the crate, such as the processor's for a system. Its files come first
        for the paths that this package doesn't have.
      without: the paths in the crate's folder that this processor or system has no use for.
      choice: files that come in place of this package's own, if a `select` takes them.
      only: the only paths there that it does have a use for, if it does the whole crate in another way.
      generated: rules that make more of this package's files, each at its path below `generated/`.
    """
    label = native.package_relative_label(over or crate)
    for name, folders in {"proofs": ["proofs/"], "specs": ["specs/", "lemmas/"], "src": ["src/"]}.items():
        _laid_out(
            name = name,
            choice = choice,
            folders = folders,
            is_other = only != None,
            only = only or [],
            own = native.glob([folder + "**" for folder in folders], allow_empty = True) + generated,
            shared = label.same_package_label(name if over else label.name + "_files"),
            visibility = ["//visibility:public"],
            without = without,
        )
    _root(name = "root", srcs = ":src", visibility = ["//visibility:public"])

    # This package's own files alone, as `NAME_files` has a crate's.
    native.filegroup(
        name = "files",
        srcs = native.glob(["BUILD.bazel", "src/**", "specs/**", "lemmas/**", "proofs/**"], allow_empty = True),
        visibility = ["//visibility:public"],
    )

def with_files_instead(attributes, arm64, macos, macos_by = "target", every_target = False):
    """The crate's attributes, which take the files of one of those packages when the compiler is built for that.

    A Mac's processor is an ARM64 one too, so a crate that names both takes only the files of `macos` there.
    With `macos_by = "library"` it takes those when its own code runs on macOS (../targets/BUILD.bazel). Only `std` says so.
    With `every_target` the crate's own files are for x86-64 Linux alone, and `arm64` is for ARM64 Linux alone. Then a
    target that has no package here can't be built, instead of taking another one's files.
    """
    if macos_by not in ["target", "library"]:
        fail("`macos_by` is %s, and can be target or library" % macos_by)
    by_library = macos and macos_by == "library"
    chosen = {}
    if macos:
        chosen[Label("//targets:runs_on_macos" if by_library else "//targets:macos")] = native.package_relative_label(macos)
    if arm64:
        for setting in ["arm64_linux", "macos"] if by_library else ["arm64_linux"] if macos or every_target else ["arm64"]:
            chosen[Label("//targets:" + setting)] = native.package_relative_label(arm64)
    if not chosen and not every_target:
        return attributes

    def choose(attribute, own, wrapped):
        found = {setting: package.same_package_label(own) for setting, package in chosen.items()}
        if wrapped:
            found = {setting: [label] for setting, label in found.items()}
        others = Label("//targets:x86_64_linux") if every_target else "//conditions:default"
        return select(
            found | {others: attributes[attribute]},
            no_match_error = "this crate needs files of its own for each target, and has none for this one",
        )

    return attributes | {
        "proofs": choose("proofs", "proofs", True),
        "root": choose("root", "root", False),
        "specs": choose("specs", "specs", True),
        "srcs": choose("srcs", "src", True),
    }

# ../bootstrap/steps.sh reads a crate's `deps` as text, for x86-64 Linux: each line that begins with a label is one. So
# what only another target has stays on the line of its `on_arm64(` or `on_macos(`.

def on_x86(deps):
    return select({Label("//targets:arm64"): [], "//conditions:default": deps})

def on_arm64(deps):
    return select({Label("//targets:arm64"): deps, "//conditions:default": []})

def on_linux(deps):
    return select({Label("//targets:macos"): [], "//conditions:default": deps})

def on_macos(deps):
    return select({Label("//targets:macos"): deps, "//conditions:default": []})
