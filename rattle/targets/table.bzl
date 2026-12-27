# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What the tables of the targets and of their processors are made with. all.bzl has the list of them.

../bootstrap/recheck/for-target.sh reads the tables as text: `system`, `files`, `files_where_it_runs` and `deps` have to be
written out there, with nothing computed. ../bootstrap/recheck/layout.py compares what it finds with what Bazel does.
"""

def _by_crate(table, part, entries):
    """A crate has two labels if its name is its folder's, so the same one could stand there twice."""
    found = {}
    for crate, its in entries.items():
        crate = Label(crate)
        if crate in found:
            fail("the table of %s has %s twice in `%s`" % (table, crate, part))
        found[crate] = [Label(it) for it in its] if type(its) == "list" else Label(its)
    return found

def _sources(files, crates):
    """What ../compiler/lemmas_test.sh reads: the packages with files for a shared crate, and the crates of the target's own."""
    crates = [Label(it) for it in crates]
    return [it.same_package_label("files") for it in files.values()] + [it.same_package_label(it.name + "_files") for it in crates]

def _libraries(entries):
    return {Label(it): name for it, name in entries.items()}

def processor(name, files = {}, deps = {}, logic = {}, crates = []):
    """What a processor has of its own on every system.

    Args:
      name: the setting of //targets for all targets with it.
      files: as a target's.
      deps: as a target's.
      logic: the libraries that the compiler's own proofs have for it alone, such as its model.
      crates: as a target's.
    """
    files = _by_crate(name, "files", files)
    return struct(
        name = name,
        deps = _by_crate(name, "deps", deps),
        files = files,
        logic = _libraries(logic),
        sources = _sources(files, crates),
    )

def calls(library, needs, host, read):
    """How the logic of a system's programs names its calls (../logic/system/stated.bzl).

    Args:
      library: what stands in the place of Linux's `RattleSystem`.
      needs: the libraries that it imports.
      host: those that a program's verdict takes besides.
      read: the folders that a reader has to trust then, instead of Linux's signatures.
    """
    return struct(host = _libraries(host), library = Label(library), needs = _libraries(needs), read = read)

def target(name, setting, system, processor = None, files = {}, files_where_it_runs = {}, deps = {}, logic = {}, calls = None, crates = []):
    """What a target has of its own.

    Args:
      name: what `--define=target=` calls it. Its folder has that name too.
      setting: the setting of //targets that a `select` takes for it.
      system: what `--define=library=` calls the system that its programs run on. So far no two targets can share one but linux.
      processor: the table of its processor. Without one that is x86-64, and it takes what `on_x86` gives.
      files: for a shared crate, the package that has other files for it (../bazel/instead.bzl), before its processor's.
      files_where_it_runs: the same, but only for code that runs on this system itself. A compiler for it runs on Linux while
        it is built, and takes `files` then.
      deps: what a shared crate needs besides, after what its processor adds.
      logic: the libraries that the compiler's own proofs have for this target alone.
      calls: how the logic names its system's calls, if that isn't linux.
      crates: those that lie in its folders, for ../compiler/lemmas_test.sh, which reads each crate's specs and lemmas.
    """
    if (system == "linux") != (calls == None):
        fail("the table of %s needs `calls` if its system isn't linux, and only then" % name)
    shared = processor or struct(name = None, deps = {}, files = {}, logic = {}, sources = [])
    own_deps, own_files = _by_crate(name, "deps", deps), _by_crate(name, "files", files)
    files_where_it_runs = _by_crate(name, "files_where_it_runs", files_where_it_runs)
    return struct(
        name = name,
        calls = calls,
        deps = {crate: shared.deps.get(crate, []) + own_deps.get(crate, []) for crate in shared.deps | own_deps},
        files = shared.files | own_files,
        files_where_it_runs = files_where_it_runs,
        logic = _libraries(logic),
        made_on = Label("//targets:made_on_" + system) if calls else None,
        processor = shared.name,
        processor_logic = shared.logic,
        runs_on = Label("//targets:runs_on_" + system) if calls else None,
        setting = Label("//targets:" + setting),
        sources = shared.sources + _sources(own_files, crates) + _sources(files_where_it_runs, []),
        system = system,
    )
