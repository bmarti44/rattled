# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""A processor's or a system's own files for a crate that others share.

The crate stays one, with one name and one folder, and names no target. A processor or a system that needs some files to
differ has a package for them, laid out as the crate is, with `files_instead`. The target's table says which package is for
which crate, and `rattle_library` takes its files when the compiler is built for that.
"""

load(":visibility.bzl", "visible_by_default")
load("//targets:all.bzl", "CRATES", "NEVER_SHARED", "TARGETS")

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
    # The crate's own rule names them (with_files_instead).
    visibility = visible_by_default() + [native.package_relative_label(crate).same_package_label("__pkg__")]
    for name, folders in {"proofs": ["proofs/"], "specs": ["specs/", "lemmas/"], "src": ["src/"]}.items():
        _laid_out(
            name = name,
            choice = choice,
            folders = folders,
            is_other = only != None,
            only = only or [],
            own = native.glob([folder + "**" for folder in folders], allow_empty = True) + generated,
            shared = label.same_package_label(name if over else label.name + "_files"),
            visibility = visibility,
            without = without,
        )
    _root(name = "root", srcs = ":src", visibility = visibility)

    # This package's own files alone, as `NAME_files` has a crate's.
    native.filegroup(
        name = "files",
        srcs = native.glob(["BUILD.bazel", "src/**", "specs/**", "lemmas/**", "proofs/**"], allow_empty = True),
        visibility = visible_by_default(),
    )

def with_files_instead(name, attributes):
    """The crate's attributes, with what the target's table has for it (../targets/all.bzl) when the compiler is built for that.

    Without an entry there, the target takes the crate's own files.
    """
    crate = native.package_relative_label(name)
    if crate in CRATES:
        native.filegroup(name = name + "_by_target", tags = ["manual"], visibility = [Label("//targets:__pkg__")])

    chosen = {it.setting: it.files[crate] for it in TARGETS if crate in it.files}
    chosen |= {it.runs_on: it.files_where_it_runs[crate] for it in TARGETS if crate in it.files_where_it_runs}
    is_shared = crate not in NEVER_SHARED

    def choose(attribute, own, wrapped):
        found = {setting: package.same_package_label(own) for setting, package in chosen.items()}
        if wrapped:
            found = {setting: [label] for setting, label in found.items()}
        others = "//conditions:default" if is_shared else Label("//targets:x86_64_linux")
        return select(
            found | {others: attributes[attribute]},
            no_match_error = "this crate needs files of its own for each target, and has none for this one",
        )

    if chosen or not is_shared:
        attributes = attributes | {
            "proofs": choose("proofs", "proofs", True),
            "root": choose("root", "root", False),
            "specs": choose("specs", "specs", True),
            "srcs": choose("srcs", "src", True),
        }
    deps = {it.setting: it.deps[crate] for it in TARGETS if crate in it.deps}
    if deps:
        attributes = attributes | {"deps": attributes["deps"] + select(deps | {"//conditions:default": []})}
    return attributes

def on_x86(deps):
    """What a shared crate needs only for x86-64. ../bootstrap/steps.sh takes each line that begins with a label for a dependency."""
    return select({it.setting: [] for it in TARGETS if it.processor} | {"//conditions:default": deps})
