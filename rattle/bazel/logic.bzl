# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: a library can also be in the base already, a compiler's target can have other ones, and a
# Mac's `sha256sum` is found. A test can read what a build checked of the logic, and which
# of its libraries another logic has.

"""The antt sources that the compiler reads when it proves a crate."""

load(":antt.bzl", "AnttLibraryInfo")

LogicInfo = provider(
    doc = "The logic's libraries.",
    fields = {
        "bases": "The `hashes` of each logic that this one adds to, at any depth.",
        "checked": "The File of antt's cache for the libraries, if they have been checked.",
        "hashes": "The File that lists the libraries, each with a hash of its files.",
        "roots": "Each library's name and a file directly in its src/, with dependencies first.",
        "sources": "A depset of the libraries' Files.",
    },
)

def _is_plain(name):
    return name.replace("_", "").isalnum()

def _root(files):
    """Returns a file directly in a library's src/, and checks that each is a module below that."""
    root = sorted(files, key = lambda file: len(file.dirname))[0]
    for file in files:
        names = file.path.removeprefix(root.dirname + "/").removesuffix(".antt").split("/")
        if not (root.dirname.endswith("/src") and file.path.startswith(root.dirname + "/") and all([_is_plain(it) for it in names])):
            fail("%s isn't a module of its library" % file.path)
    return root

def _hashing(ctx, roots, libraries):
    """The commands that print each library's name with the hash of its files."""
    lines = []
    for name, files in libraries.items():
        folder = roots[name].dirname
        paths = " ".join([file.path.removeprefix(folder + "/") for file in files])
        lines.append("bash %s %s '%s' %s" % (ctx.file._script.path, name, folder.replace("'", "'\\''"), paths))
    return lines

def _logic_impl(ctx):
    base = ctx.attr.base[LogicInfo] if ctx.attr.base else None
    libraries = {}
    for target, name in ctx.attr.libraries.items():
        if base and base.roots.get(name) == _root(target[AnttLibraryInfo].srcs):
            continue # the same library
        if name in libraries or base and name in base.roots:
            fail("the logic already has a library named %s" % name)
        if not _is_plain(name):
            fail("a library's name has only letters, digits and `_`, unlike %r" % name)
        libraries[name] = target[AnttLibraryInfo].srcs

    roots = {name: _root(files) for name, files in libraries.items()}
    sources = [file for files in libraries.values() for file in files]

    earlier = [base.hashes] if base else []
    lines = ["cat " + file.path for file in earlier] + _hashing(ctx, roots, libraries)

    hashes = ctx.actions.declare_file(ctx.label.name + ".hashes")
    ctx.actions.run_shell(
        command = "set -e\nexec > %s\n%s" % (hashes.path, "\n".join(lines)),
        inputs = [ctx.file._script] + earlier + sources,
        outputs = [hashes],
        use_default_shell_env = True,
    )
    info = LogicInfo(
        bases = base.bases + earlier if base else [],
        checked = None,
        hashes = hashes,
        roots = (base.roots if base else {}) | roots,
        sources = depset(sources, transitive = [base.sources] if base else []),
    )
    return [info, DefaultInfo(files = info.sources), OutputGroupInfo(hashes = [hashes])]

logic = rule(
    implementation = _logic_impl,
    attrs = {
        "base": attr.label(doc = "A logic that this one adds to.", providers = [LogicInfo]),
        "libraries": attr.label_keyed_string_dict(doc = "Each library with its name, after those that it imports. The base may have it too."),
        "_script": attr.label(default = "//bazel:hash_library.sh", allow_single_file = True),
    },
)

def _hashes_instead_impl(ctx):
    hashes = ctx.attr.logic[LogicInfo].hashes
    if not ctx.attr.libraries:
        return [DefaultInfo(files = depset([hashes]))]

    libraries = {name: target[AnttLibraryInfo].srcs for target, name in ctx.attr.libraries.items()}
    lines = _hashing(ctx, {name: _root(files) for name, files in libraries.items()}, libraries)
    own = ctx.actions.declare_file(ctx.label.name + ".hashes")

    # Where the logic has the last of them, all of them stand.
    merge = "awk 'NR == FNR { own[$1]; last = $1; text = text $0 \"\\n\"; next } $1 == last { printf \"%s\", text } !($1 in own)'"
    ctx.actions.run_shell(
        command = "set -e\n{\n%s\n} > %s.own\n%s %s.own %s > %s" % ("\n".join(lines), own.path, merge, own.path, hashes.path, own.path),
        inputs = [ctx.file._script, hashes] + [file for files in libraries.values() for file in files],
        outputs = [own],
        use_default_shell_env = True,
    )
    return [DefaultInfo(files = depset([own]))]

hashes_instead = rule(
    doc = "The hashes of a logic, but with those of some other libraries in the place of its own.",
    implementation = _hashes_instead_impl,
    attrs = {
        "libraries": attr.label_keyed_string_dict(doc = "Each library with its name, after those that it imports. The logic has the last name."),
        "logic": attr.label(mandatory = True, providers = [LogicInfo]),
        "_script": attr.label(default = "//bazel:hash_library.sh", allow_single_file = True),
    },
)

def _logic_test_impl(ctx):
    hashes = ctx.attr._logic[LogicInfo].hashes
    words = ["LOGIC_HASHES=" + hashes.short_path, ctx.executable.program.short_path, '"$TEST_TMPDIR/cache"']
    for name, root in ctx.attr._logic[LogicInfo].roots.items():
        words += [name, root.short_path.rpartition("/")[0]]

    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    tools = [ctx.executable.compiler] if ctx.attr.compiler else []
    checked = [ctx.attr.checked_logic[LogicInfo].checked] if ctx.attr.checked_logic else []
    words = ["RATTLE=" + tool.short_path for tool in tools] + ["CHECKED_LOGIC=" + folder.short_path for folder in checked] + words
    if ctx.attr.library_logic:
        # Its folders are among the test's own, so the names in its list are enough to find them.
        library = ctx.attr.library_logic[LogicInfo]
        own = ctx.attr._logic[LogicInfo].roots
        for name, root in library.roots.items():
            if own.get(name) != root:
                fail("the test's logic has another %s than %s" % (name, ctx.attr.library_logic.label))
        given = [library.hashes, library.checked]
        words = ["LIBRARY_LOGIC_HASHES=" + given[0].short_path, "CHECKED_LIBRARY_LOGIC=" + given[1].short_path] + words
        checked += given
    ctx.actions.write(script, "#!/bin/sh\nexec env %s\n" % " ".join(words + ['"$@"']), is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([ctx.executable.program, hashes] + tools + checked + ctx.files.data + ctx.files._logic))]

logic_test = rule(
    doc = "Runs a program on a folder for antt's cache, each library's name and folder, and then the test's args. Their list is in $LOGIC_HASHES.",
    implementation = _logic_test_impl,
    test = True,
    attrs = {
        "checked_logic": attr.label(doc = "The program finds what a build has checked of the logic in $CHECKED_LOGIC, and needn't check it again.", providers = [LogicInfo]),
        "compiler": attr.label(doc = "The program finds it in $RATTLE.", executable = True, cfg = "target"),
        "data": attr.label_list(allow_files = True),
        "library_logic": attr.label(doc = "The checked logic with which the build proves the library. The program finds its list in $LIBRARY_LOGIC_HASHES, and what a build has checked of it in $CHECKED_LIBRARY_LOGIC.", providers = [LogicInfo]),
        "program": attr.label(allow_files = True, executable = True, cfg = "target"),
        "_logic": attr.label(default = "//bazel:linux_logic"),
    },
)
