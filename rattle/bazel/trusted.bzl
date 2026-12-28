# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a library's files count by the folder that they lie in too, and each has to be there.

"""Keeps the logic's trusted definitions apart from its lemmas."""

load(":antt.bzl", "AnttLibraryInfo")

# A file with each item on one line, less the lines that are just a comment. A library may declare its own Proofs/.
_CODE = """code() {
    sed -E -e '/-}/!s/^ *--.*//' -e '/^ *$/d' -e '/^pub mod Proofs$/d' "$1" | sed -e :a -e '$!N' -e 's/\\n[[:blank:]}]/ /' -e ta -e P -e D
}
name='(^|[^[:alnum:]_])Proofs'"""

def _folder_of(file):
    """The folder of the library that a file belongs to: its project file lies there, and all else in src/ below it."""
    path = file.short_path
    return path.split("/src/")[0] if "/src/" in path else path.rpartition("/")[0]

def _shown(folder):
    """What a list calls a folder. Another repository is @NAME there, and Bazel has it at ../+RULE+NAME."""
    if not folder.startswith("../"):
        return folder
    repository, slash, rest = folder.removeprefix("../").partition("/")
    return "@" + [part for part in repository.split("+") if part][-1] + slash + rest

def _listed(folders):
    """The same the other way round, by what @NAME is for this module. So no other repository of that name counts."""
    return ["../" + Label(it + "//:BUILD.bazel").repo_name if it.startswith("@") else it for it in folders]

def _trusted_test_impl(ctx):
    info = ctx.attr.library[AnttLibraryInfo]
    lines = ["#!/bin/sh", "status=0", _CODE]
    folders = _listed(ctx.attr.folders)

    # A library may be laid out in another's folder, as a system's calls are in logic/system. So its files tell where it lies.
    laid_out = [entry.split("=")[0] for entry in info.layout.to_list()]
    lie_in = [_folder_of(it) for it in info.sources.to_list()]
    for folder in {it: None for it in laid_out + lie_in}:
        is_below = any([(folder + "/").startswith(it + "/") for it in ctx.attr.below])
        if folder.endswith("/tests") or not (is_below or folder in folders):
            lines.append("echo '%s is below a trusted library'; status=1" % _shown(folder))

    sources = [
        it
        for it in info.sources.to_list()
        if _folder_of(it) in folders and "/src/" in it.short_path and "/src/Proofs" not in it.short_path
    ]
    for it in sources:
        lines.append("[ -r {path} ] && [ -s {path} ] || {{ echo '{path} is missing or empty'; status=1; }}".format(path = it.short_path))
        is_listed = it.short_path in ctx.attr.with_proofs
        lines.append("code {path} | grep -qE \"$name\" {test} {{ echo '{path} {wrong}'; status=1; }}".format(
            path = it.short_path,
            test = "||" if is_listed else "&&",
            wrong = "no longer imports Proofs/" if is_listed else "imports Proofs/",
        ))
        lines.append("code {path} | grep -E 'pub[[:blank:]]+(use|from)[[:blank:]]' | grep -E \"$name\" && {{ echo '{path} exports Proofs/'; status=1; }}".format(
            path = it.short_path,
        ))

    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, "\n".join(lines + ["exit $status", ""]), is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles(sources))]

trusted_test = rule(
    doc = "Fails if a trusted library depends on a library of lemmas, or if one of its files imports Proofs/.",
    implementation = _trusted_test_impl,
    test = True,
    attrs = {
        "below": attr.string_list(doc = "The other folders that they may depend on."),
        "folders": attr.string_list(doc = "The trusted libraries. @NAME is another repository."),
        "library": attr.label(doc = "The last of them.", providers = [AnttLibraryInfo]),
        "with_proofs": attr.string_list(doc = "The files that do import Proofs/."),
    },
)
