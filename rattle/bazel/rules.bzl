# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: --output_groups=mir gives the MIR, a verdict can take whole crates, an unproved
# program has checks and says so where it needs a proof, ../verdict.sh finds what it needs, no edition
# before 2021 is taken, a rattle_test takes data, a crate can have other files for a target,
# a program for another target than x86-64 needs a compiler for that one, macOS has foreign code in a library, a test
# program's variants share its proof and can share the step for its verdict, --output_groups=own_proofs gives a crate's own
# theorems, or what it is compiled to if nothing proves it, and a program can do without `core`. For a proved
# library, program or test, --output_groups=crate_theorem asks for just its crate's theorem. A program or test that isn't
# proved itself gives it too, if its crate is a target of its own that is.

"""Rules for the crates that this compiler builds.

Each step is its own action, so no crate waits for another's object or proofs. Compiling reads only the
crate's source and its direct dependencies' interfaces, so an edit stops at the first crate whose
interfaces stay the same. Proving also reads those dependencies' contracts, and the standard library's.

An unproved binary links the standard library's code at O3, whatever the level of its own.

A binary gets a dev build, or with `o3 = True` the fastest code (compiler/backend). A proved one is compiled whole,
by its verdict. In an unproved dev build, each object also reads the generic and inline bodies of every crate below.

The code of a program without a verdict checks while it runs what a proof would show, unless it says `unchecked = True`.
That goes for each crate below it, proved or not, but for the standard library. So each other library has two sets of
files. Those without checks lie in `_unchecked/`. They are what its proofs are about, and all that a proved program needs.

NAME.tests is the same crate as a library, with its tests. Building a proved crate proves that too, and every crate below.
Building an unproved one proves nothing, and nor does building a library with `--output_groups=code`.
Only ../verdict.sh gives a verdict that counts, from the output group `verdict`.

A crate is identified by its target's name alone, so two crates in one program can't share one.
TODO(crate-ids): give each crate an id apart from its name.
"""

load(":dev.bzl", "dev_script")
load(":foreign.bzl", "FOREIGN_ATTRIBUTES", "ForeignInfo", "compile_shims", "foreign_info", "image_library", "link_image", "link_library")
load(":instead.bzl", "with_files_instead")
load(":limits.bzl", "LIMIT_ATTRIBUTES", "limit_words")
load(":malloc.bzl", "MALLOC_TUNING")
load(":proofs.bzl", "PROOF_ATTRIBUTES", "ProofInfo", "crate_name", "crate_words", "if_io_tests", "is_io_harness", "is_library", "prove_and_compile", "prove_crate")
load(":visibility.bzl", "visible_by_default")
load("//targets:all.bzl", "where_it_is_made", "where_it_runs")

CrateInfo = provider(
    doc = "A compiled crate.",
    fields = {
        "interface": "The File of its signatures and types, which its dependents are checked against.",
        "codegen_interface": "The File of its layouts and inline functions, for its dependents' code.",
        "mir": "A depset of the File of its MIR and those of all the crates below it, for the interpreter.",
        "objects": "A depset of its baseline object File and those of all the crates below it. The library's are at O3.",
        "unoptimized_objects": "The same, with the library's baseline objects too.",
        "bodies": "A depset of the File of its bodies, and those of all the crates below it.",
        "named_interfaces": "A depset of its name with its interface, and those of all the crates below it.",
        "exports": "A depset of the File of its generic and inline bodies, and those of all the crates below it.",
        "dev_objects": "Like objects, for a dev build.",
        "o3_objects": "Like objects, at O3.",
        "whole_program_object": "The File of one object at O3, for it and all the crates below it.",
        "test_list": "The File that lists its tests.",
        "unchecked": "The same crate without checks, as another CrateInfo, or None if this one has none.",
    },
)

VerdictInfo = provider(
    doc = "What a proved program's executable is compiled from, for //tests/before_proofs. It has no foreign code.",
    fields = {
        "bodies": "The File of each crate's bodies, in the order of the verdict's theorems.",
        "hints": "The Files of the bodies that guide the verdict.",
        "others": "The other Files that the words name.",
        "words": "The verdict's options.",
    },
)

_ProgramInfo = provider(
    doc = "What a program shares with another that has it as `same_crate_as`.",
    fields = {
        "checks": "The checks of its tests' proofs.",
        "crate": "Its CrateInfo.",
        "made_from": "All that those are made from, by the attribute's name.",
        "proof": "Its ProofInfo, or None if it isn't proved.",
        "twins": "What its verdict's step made for others too, by their names: the File of each one's `executable`, all that the step was `told` for it, the Files that are `listed` beside it, and what the verdict `rests_on`.",
    },
)

# How a crate is compiled. Only a library is compiled in two ways, and the second needs a place of its own.
_CHECKED = struct(folder = "", options = [])
_UNCHECKED = struct(folder = "", options = ["--unchecked"])
_UNCHECKED_TOO = struct(folder = "_unchecked/", options = ["--unchecked"])

# This leaves the amount to the compiler.
_DEFAULT_FUEL = -1

# Every unproved program waits for the library's code at O3.
_LIBRARY_THREADS = 8

# Its files are those that other targets replace.
_SHARED_FILES_TARGET = "x86_64-linux"

# Only a finished program is checked, since our compiler for x86-64 has to compile and prove the crates of a compiler for
# another target. So a library alone builds without a word, with that target's files and x86-64's code.
_FOR_TARGET = """
said=$("$3" --version) || exit
case $said in
  *" for $4,"*) ;;
  *)
    echo "error: the crates have the files for $4, and the compiler is another target's. It says: $said" >&2
    echo "  Build with --define=target=NAME, and the NAME that the compiler says" >&2
    exit 1
    ;;
esac
"""

def _mode(ctx):
    """How a program is compiled, or a crate for its own sake. What is proved needs no checks."""
    is_proved = getattr(ctx.attr, "proved", False)
    if is_proved and ctx.attr.unchecked:
        fail("`unchecked` needs `proved = False`")
    return _UNCHECKED if is_proved or ctx.attr.unchecked else _CHECKED

def _compiled_in(mode, crate):
    return crate if mode == _CHECKED else crate.unchecked or crate

def _dependencies(ctx, mode):
    return [_compiled_in(mode, dep[CrateInfo]) for dep in ctx.attr.deps]

def _declare(ctx, mode, extension):
    return ctx.actions.declare_file("%s%s.%s" % (mode.folder, ctx.label.name, extension))

def _run_step(ctx, mode, step, extension, arguments, inputs, other_outputs = [], least_threads = 1):
    threads = max(ctx.attr.threads, least_threads)
    output = _declare(ctx, mode, extension)

    common = ctx.actions.args()
    common.add(step)
    common.add_all(crate_words(ctx) + mode.options)
    common.add("--threads", threads)
    common.add("--output", output)
    if output.extension == "unproved":
        common.add("--unproved")
    common.add_all(limit_words(ctx))

    ctx.actions.run(
        executable = ctx.executable._rattle,
        arguments = [common, arguments],
        inputs = inputs,
        outputs = [output] + other_outputs,
        env = MALLOC_TUNING,
        execution_requirements = {"cpu:%d" % threads: ""},
        mnemonic = "Rattle" + step.title().replace("-", ""),
        progress_message = "Running the %s step of %%{label}" % step,
    )
    return output

def _run_source_step(ctx, mode, step, extension, codegen_interfaces = [], other_outputs = {}, options = []):
    interfaces = [dep.interface for dep in _dependencies(ctx, mode)]

    arguments = ctx.actions.args().add_all(options)
    if ctx.attr.proved:
        arguments.add("--proved")
    arguments.add_all(interfaces, before_each = "--interface")
    arguments.add_all(codegen_interfaces, before_each = "--codegen-interface")
    for option, file in other_outputs.items():
        arguments.add(option, file)
    arguments.add(ctx.file.root)
    return _run_step(ctx, mode, step, extension, arguments, ctx.files.srcs + interfaces + codegen_interfaces, other_outputs.values())

def _for_constants(ctx, mode):
    """The codegen interfaces that every step of the crate takes. Most crates need none, and wait for none."""
    return [dep.codegen_interface for dep in _dependencies(ctx, mode)] if ctx.attr.const_eval else []

def _optimize(ctx, mode, extension, options, bodies, below, least_threads = 1):
    arguments = ctx.actions.args().add(bodies).add_all(below).add_all(options)
    return _run_step(ctx, mode, "object", extension, arguments, depset([bodies], transitive = [below]), least_threads = least_threads)

def _fuel_options(ctx):
    return [] if ctx.attr.fuel == _DEFAULT_FUEL else ["--fuel", str(ctx.attr.fuel)]

def _above(file, below):
    return depset([file], transitive = below, order = "postorder")

def _check_names(named_interfaces):
    targets = {}
    for name, interface in named_interfaces.to_list():
        first = targets.setdefault(name, interface.owner)
        if first != interface.owner:
            fail("%s and %s are both crates named `%s`, so rename one" % (first, interface.owner, name))

def _compile(ctx, mode, unchecked = None):
    deps = _dependencies(ctx, mode)
    below = [dep.codegen_interface for dep in deps]

    layouts = _declare(ctx, mode, "rtc")
    export = _declare(ctx, mode, "rtg")
    bodies = _run_source_step(ctx, mode, "bodies", "rtb", below, {"--export-output": export})
    exports_below = depset(transitive = [dep.exports for dep in deps])
    bodies_below = depset(transitive = [dep.bodies for dep in deps])

    # `rattle build` links the .rts that lies beside a crate's interface, or with `--baseline` the .rto. At O3 it reads the .rtb.
    ships_optimized = is_library(ctx) and not ctx.attr.keeps_tests
    plain, optimized, threads = ("baseline.rto", "rto", _LIBRARY_THREADS) if ships_optimized else ("rto", "crates.rts", 1)
    baseline = _run_source_step(ctx, mode, "object", plain, below, options = ["--baseline"])
    at_o3 = _optimize(ctx, mode, optimized, ["-O3"], bodies, bodies_below, threads)
    if ships_optimized:
        dev = _declare(ctx, mode, "rts")
        ctx.actions.symlink(output = dev, target_file = at_o3)
    else:
        dev = _optimize(ctx, mode, "rts", _fuel_options(ctx), bodies, exports_below)

    interface = _run_source_step(ctx, mode, "interface", "rti", below, {"--codegen-output": layouts})
    named_interfaces = depset([(crate_name(ctx), interface)], transitive = [dep.named_interfaces for dep in deps])
    _check_names(named_interfaces)

    return CrateInfo(
        interface = interface,
        codegen_interface = layouts,
        mir = depset([_run_source_step(ctx, mode, "mir", "rtm", _for_constants(ctx, mode))], transitive = [dep.mir for dep in deps]),
        objects = _above(at_o3 if ships_optimized else baseline, [dep.objects for dep in deps]),
        unoptimized_objects = _above(baseline, [dep.unoptimized_objects for dep in deps]),
        bodies = depset([bodies], transitive = [bodies_below]),
        named_interfaces = named_interfaces,
        exports = depset([export], transitive = [exports_below]),
        dev_objects = _above(dev, [dep.dev_objects for dep in deps]),
        o3_objects = _above(at_o3, [dep.o3_objects for dep in deps]),
        whole_program_object = _optimize(ctx, mode, "program.rts", ["-O3", "--whole-program"], bodies, bodies_below),
        test_list = _run_source_step(ctx, mode, "test-list", "test-list", below),
        unchecked = unchecked,
    )

def _runtime_options(ctx):
    words = []
    for name in _RUNTIME_CONFIG:
        if getattr(ctx.attr, name, 0):
            words += ["--" + name.replace("_", "-"), str(getattr(ctx.attr, name))]
    return words

def _link(ctx, step, extension, objects, options = [], images = []):
    arguments = ctx.actions.args().add_all(options).add_all(objects)
    arguments.add_all(_runtime_options(ctx))
    return _run_step(ctx, _mode(ctx), step, extension, arguments, depset(images, transitive = [objects]))

def _image(ctx):
    """The options that name a program's foreign code, and the files that those need.

    On macOS that is a library beside the program, and the compiler doesn't read it. Only a Mac can make it, so elsewhere
    the program just names one with the crate's name.
    """
    image = ctx.executable.image
    if image:
        return ["--image", image.path], [image]
    return ["--image", ctx.file.library.basename if ctx.file.library else crate_name(ctx) + ".dylib"], []

def _check_level(ctx):
    if ctx.attr.o3 and ctx.attr.baseline:
        fail("a program has only one of `o3` and `baseline`")
    if ctx.attr.fuel != _DEFAULT_FUEL and (ctx.attr.o3 or ctx.attr.baseline):
        fail("only a dev build takes `fuel`")
    if ctx.attr.whole_program and not ctx.attr.o3:
        fail("`whole_program` needs `o3`")
    if _profile(ctx) and not ctx.attr.o3:
        fail("`profile` needs `o3`")

def _profile(ctx):
    return getattr(ctx.files, "profile", [])

def _level_options(ctx):
    _check_level(ctx)
    if ctx.attr.baseline:
        return ["--baseline"]

    words = ["-O3"] if ctx.attr.o3 else _fuel_options(ctx)
    if ctx.attr.whole_program:
        words.append("--whole-program")
    if not getattr(ctx.attr, "fallback", True):
        words.append("--no-fallback")
    return words + [word for file in _profile(ctx) for word in ["--profile", file.path]]

def _hints(ctx, crate):
    """The bodies that guide a verdict."""
    return [] if ctx.attr.baseline else crate.bodies.to_list()

def _unproved_objects(ctx, crate):
    _check_level(ctx)
    if ctx.attr.o3:
        return depset([crate.whole_program_object]) if ctx.attr.whole_program else crate.o3_objects
    return crate.objects if ctx.attr.baseline else crate.dev_objects

def _interfaces_for_proofs(ctx):
    return [dep.interface for dep in _dependencies(ctx, _UNCHECKED)]

def _prove(ctx, is_program):
    is_shared = not (is_program or ctx.attr.keeps_tests)
    return prove_crate(ctx, _interfaces_for_proofs(ctx), _for_constants(ctx, _UNCHECKED), is_shared)

def _verdict(ctx, proof, options, bodies, listed, own, twins):
    interfaces = _interfaces_for_proofs(ctx) if is_io_harness(ctx) else []
    return prove_and_compile(ctx, proof, options + if_io_tests(ctx, interfaces), bodies, interfaces + _profile(ctx), listed, own, twins)

def _lists(ctx, name):
    """The Files that a verdict writes beside the executable of the program NAME."""
    # An IO harness with no test writes no list, so only the plain harness declares one. The two would be equal.
    listed = [name + ".verdict.axioms"] if ctx.attr.axioms and not is_io_harness(ctx) else []
    listed += [name + ".verdict.left_out"] if ctx.attr.whole_crates else []
    return [ctx.actions.declare_file(it) for it in listed]

def _told(ctx, crate, own):
    """All that a verdict's step hears of a program, but for what `made_from` compares and the crate's own files.

    What enters the claim about an executable, and what compares it between a program and a twin that the same step makes:
    - the crates, `main`, the theorems, and the specs and proofs below them: the twin takes them from the program.
    - `processor`, `axioms`, `unproved`, `logic`, and all else that the crate is made from: `made_from`.
    - the stack size, the table space, the foreign stack and `whole_crates`: `options` here.
    - the generator, the level, the fuel, `fallback` and the profile: `own` here. They choose code, and no claim names them.
    - the bodies that guide the optimizer: `bodies` here. No claim names them either.
    - the limits, the compiler, and Linux's part of the logic: the configuration, which `same_crate_as` never changes.
    What calls foreign code has no twin in its step.
    """
    whole = ["--whole-crates"] if ctx.attr.whole_crates else []
    return struct(own = own, options = _runtime_options(ctx) + whole, bodies = [] if own == ["--baseline"] else crate.bodies.to_list())

def _proved_executable(ctx, program, told):
    """Returns the executable, the lists beside it, what the verdict rests on, and what the step made for `twins`."""
    taken = program.twins.get(ctx.label.name) if ctx.attr.same_crate_as else None
    if taken:
        if taken.told != told:
            fail("%s asks for %s, and the verdict of %s made it with %s" % (ctx.label, told, ctx.attr.same_crate_as.label, taken.told))
        return taken.executable, taken.listed, taken.rests_on, {}

    twins = {}
    if ctx.attr._twins[config_common.FeatureFlagInfo].value == "together":
        for name, words in ctx.attr.twins.items():
            its = _told(ctx, program.crate, words.split(" "))
            twins[name] = struct(bodies = its.bodies, executable = ctx.actions.declare_file(name + ".verdict"), listed = _lists(ctx, name), told = its, words = its.own)
    listed = _lists(ctx, ctx.label.name)
    others = [file for twin in twins.values() for file in twin.listed]
    executable, rests_on = _verdict(ctx, program.proof, told.options, told.bodies, listed + others, told.own, twins.values())
    made = {name: struct(executable = it.executable, listed = it.listed, rests_on = rests_on, told = it.told) for name, it in twins.items()}
    return executable, listed, rests_on, made

def _publish(ctx, linked):
    executable = ctx.actions.declare_file(ctx.label.name)

    # A symbolic link would lead to the next build's file before that one is proved.
    command, tools = 'cp "$1" "$2"', []
    target = ctx.attr._target[config_common.FeatureFlagInfo].value
    if target != _SHARED_FILES_TARGET and not ctx.attr.is_compiler:
        # Otherwise a compiler that writes for another target would get this one's files without a word.
        command, tools = _FOR_TARGET + command, [ctx.executable._rattle]
    ctx.actions.run_shell(
        command = command,
        arguments = [linked.path, executable.path] + [it for tool in tools for it in [tool.path, target]],
        inputs = [linked],
        outputs = [executable],
        mnemonic = "RattlePublish",
        **({"tools": tools} if tools else {})
    )
    return executable

def _own_proofs(ctx, proof):
    """The theorems of the crate and of its tests alone. Those of the crates below it have to be asked for too."""
    tests = [ctx.attr.with_tests[ProofInfo].theorem] if ctx.attr.with_tests else []
    return depset([proof.theorem] + tests)

def _library_impl(ctx):
    # The standard library is proved, so it has no checks and only one set of files.
    crate = _compile(ctx, _CHECKED, None if is_library(ctx) else _compile(ctx, _UNCHECKED_TOO))
    own = _compiled_in(_mode(ctx), crate)
    beside = [own.bodies, own.dev_objects, own.exports, own.objects]
    code = depset([own.interface, own.codegen_interface], transitive = beside)
    common = [crate, foreign_info(ctx)]
    if not ctx.attr.proved:
        return common + [DefaultInfo(files = code), OutputGroupInfo(code = code, mir = own.mir, own_proofs = code)]

    # These can't be validations, which Bazel would run for an unproved dependent too.
    proof = _prove(ctx, is_program = False)
    groups = OutputGroupInfo(
        code = code,
        mir = own.mir,
        own_proofs = _own_proofs(ctx, proof),
        crate_theorem = depset([proof.theorem]),
    )
    return common + [proof, groups, DefaultInfo(files = depset(transitive = [code, proof.checks]))]

def _build_whole(ctx, crate):
    """Compiles every crate's bodies in one step, as a verdict would."""
    crates = crate.named_interfaces.to_list()
    words = _level_options(ctx) + _runtime_options(ctx) + ["%s=%s" % (name, interface.path) for name, interface in crates]
    inputs = depset([interface for _, interface in crates] + _profile(ctx), transitive = [crate.bodies])
    return _run_step(ctx, _mode(ctx), "build", "unproved", ctx.actions.args().add_all(words), inputs)

def _program(ctx):
    """The program's crate and proof, or those of the same crate in another program."""
    made_from = {name: str(getattr(ctx.attr, name)) for name in _ATTRIBUTES if name not in _NOT_SHARED} | {"name": crate_name(ctx)}
    if ctx.attr.same_crate_as:
        if ctx.attr.fuel != _DEFAULT_FUEL:
            fail("%s takes its code from %s, so it has no use for `fuel`" % (ctx.label, ctx.attr.same_crate_as.label))
        first = ctx.attr.same_crate_as[_ProgramInfo]
        for name, value in made_from.items():
            if first.made_from[name] != value:
                fail("%s and %s differ in `%s`, so they aren't the same crate" % (ctx.label, ctx.attr.same_crate_as.label, name))
        return first

    return _ProgramInfo(
        checks = ctx.attr.with_tests[ProofInfo].checks if ctx.attr.proved and ctx.attr.with_tests else [],
        crate = _compile(ctx, _mode(ctx)),
        made_from = made_from,
        proof = _prove(ctx, is_program = True) if ctx.attr.proved else None,
        twins = {},
    )

def _binary_impl(ctx):
    if ctx.attr.whole_crates and not ctx.attr.proved:
        fail("`whole_crates` is about the verdict, which `proved = False` leaves out")
    if foreign_info(ctx).shims:
        fail("a crate below this program calls foreign code, so the program needs `cc_deps = []`")

    program, listed, rests_on, more = _program(ctx), [], None, []
    crate = program.crate
    if ctx.attr.proved:
        told = _told(ctx, crate, _level_options(ctx))
        executable, listed, rests_on, twins = _proved_executable(ctx, program, told)
        program = _ProgramInfo(checks = program.checks, crate = crate, made_from = program.made_from, proof = program.proof, twins = twins)
        bodies = {file.owner: file for file in crate.bodies.to_list()}
        more.append(VerdictInfo(
            bodies = [bodies[file.owner] for file in program.proof.theorems.to_list()],
            hints = told.bodies,
            others = _profile(ctx),
            words = crate_words(ctx) + limit_words(ctx) + told.own + told.options,
        ))
    elif ctx.attr.o3:
        executable = _build_whole(ctx, crate)
    else:
        executable = _link(ctx, "link", "unproved", _unproved_objects(ctx, crate))
    published = _publish(ctx, executable)
    files = depset([published] + listed)
    groups = {"own_proofs": files}
    if rests_on:
        groups["crate_theorem"] = depset([program.proof.theorem])
        groups["own_proofs"] = depset([published], transitive = [_own_proofs(ctx, program.proof)])
        groups["verdict"] = depset(transitive = [files, rests_on])
    return more + [crate, program, DefaultInfo(executable = published, files = files), OutputGroupInfo(_validation = program.checks, listed = depset(listed), mir = crate.mir, **groups)]

def _its_theorem(ctx):
    """The output group `crate_theorem` of a target whose crate is another one: what that one gives.

    Bazel makes nothing and ends with 0 if a target lacks a group. The theorem says nothing of this target's own code, such as a
    test's harness or the image of a join, so a target with `proved = False` has it too.
    """
    groups = ctx.attr.crate[OutputGroupInfo]
    return {"crate_theorem": groups.crate_theorem} if hasattr(groups, "crate_theorem") else {}

def _test_impl(ctx):
    crate = _compiled_in(_mode(ctx), ctx.attr.crate[CrateInfo])
    files = [ctx.file._runner, ctx.executable.harness, ctx.executable.io_harness, crate.test_list]

    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    command = " ".join([file.short_path for file in files])
    ctx.actions.write(script, '#!/bin/sh\nexec %s "$@"\n' % command, is_executable = True)
    # On a Mac a harness may have a library.
    libraries = [harness[DefaultInfo].default_runfiles for harness in (ctx.attr.harness, ctx.attr.io_harness)]
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles(files + ctx.files.data).merge_all(libraries)), OutputGroupInfo(**_its_theorem(ctx))]

def _dev_impl(ctx):
    return [dev_script(ctx, _interfaces_for_proofs(ctx), _for_constants(ctx, _UNCHECKED))]

def _shims_impl(ctx):
    return [DefaultInfo(files = depset([_run_source_step(ctx, _mode(ctx), "shims", "rs", _for_constants(ctx, _mode(ctx)))]))]

def _imports_impl(ctx):
    mode = _mode(ctx)
    objects = _unproved_objects(ctx, _compiled_in(mode, ctx.attr.crate[CrateInfo]))
    return [DefaultInfo(files = depset([_run_step(ctx, mode, "imports", "o", ctx.actions.args().add_all(objects), objects)]))]

def _hosted_binary_impl(ctx):
    crate = _compiled_in(_mode(ctx), ctx.attr.crate[CrateInfo])
    executable = _link(ctx, "link", "unproved", _unproved_objects(ctx, crate), *_image(ctx))
    runfiles = ctx.runfiles(ctx.files.library)
    return [crate, DefaultInfo(executable = _publish(ctx, executable), runfiles = runfiles), OutputGroupInfo(mir = crate.mir, **_its_theorem(ctx))]

def _check_axioms(ctx):
    """Foreign code can run with no import, as a constructor does."""
    listed = [crate_name(ctx)] + [path.partition("::")[0] for path in ctx.attr.axioms]
    for name in ctx.attr.crate[ForeignInfo].crates.to_list():
        if name not in listed:
            fail("the crate `%s` adds foreign code to this program, so `axioms` needs a path in it" % name)

def _conditional_binary_impl(ctx):
    _check_axioms(ctx)
    crate, proof = _compiled_in(_UNCHECKED, ctx.attr.crate[CrateInfo]), ctx.attr.crate[ProofInfo]
    options, images = _image(ctx)
    options += _level_options(ctx) + _runtime_options(ctx)

    listed = ctx.actions.declare_file(ctx.label.name + ".verdict.axioms")
    executable, rests_on = prove_and_compile(ctx, proof, options, _hints(ctx, crate), images + _profile(ctx), [listed])
    published = _publish(ctx, executable)
    files = depset([published, listed])
    return [crate, DefaultInfo(executable = published, files = files), OutputGroupInfo(_validation = proof.checks, mir = crate.mir, verdict = depset(transitive = [files, rests_on]), **_its_theorem(ctx))]

_IMAGE = {
    "image": attr.label(doc = "The executable with a program's foreign code.", executable = True, cfg = "target"),
    "library": attr.label(doc = "What macOS has instead, if this is a Mac.", allow_single_file = True),
}

_STEP_ATTRIBUTES = LIMIT_ATTRIBUTES | {
    "is_compiler": attr.bool(doc = "Whether it is a compiler for the chosen target. Then one for another target may build it."),
    "large": attr.bool(doc = "Its proving steps reserve more memory. Outside the library and the compiler, its theorem also has fewer threads."),
    "proof_megabytes": attr.int(doc = "The memory that each step of proving reserves, or only the theorem of a large crate, if that needs more than most."),
    "threads": attr.int(doc = "Threads for each step, though proving uses at least 12. Raise it for a large crate.", default = 1),
    "unchecked": attr.bool(doc = "Whether an unproved crate or program leaves out the checks that replace its proof."),
    # With cfg = "exec", Bazel would build and prove the compiler a second time.
    "_rattle": attr.label(default = "//bazel:rattle", executable = True, cfg = "target"),
    "_target": attr.label(default = "//targets:target"),
}

_FUEL = {
    "fuel": attr.int(
        doc = "A dev build's budget. A verdict gives every crate the binary's, and otherwise each crate has its own.",
        default = _DEFAULT_FUEL,
    ),
}

_LEVEL = {
    "baseline": attr.bool(doc = "Whether to use only the baseline generator, for testing the compiler."),
    "o3": attr.bool(doc = "Whether to run every pass, for a release."),
    "whole_program": attr.bool(doc = "Whether O3 optimizes all the crates as one."),
}

_FALLBACK = {
    "fallback": attr.bool(doc = "Whether O3 or a verdict may try again with fewer optimizations if its first try fails.", default = True),
    "profile": attr.label(doc = "What ran when it was last measured, which guides O3.", allow_single_file = [".txt"]),
}

_LINK_ATTRIBUTES = _STEP_ATTRIBUTES | _FUEL | _LEVEL | {"crate": attr.label(providers = [CrateInfo])}

_ATTRIBUTES = _STEP_ATTRIBUTES | _FUEL | FOREIGN_ATTRIBUTES | PROOF_ATTRIBUTES | {
    "const_eval": attr.bool(doc = "Its constants run another crate's `const fn`, or need the layout of another crate's type."),
    "crate_edition": attr.string(doc = "The edition that its `.rs` files were written for. In 2021, some temporaries end later. For an older one, run `cargo fix --edition` first.", values = ["", "2021", "2024"]),
    "crate_env": attr.string_dict(doc = "What `env!` and `option_env!` find."),
    "crate_features": attr.string_list(doc = "The features for `cfg` in its `.rs` files."),
    "debug_assertions": attr.bool(doc = "Whether its `.rs` files have them.", default = True),
    "deps": attr.label_list(doc = "The crates that it names.", providers = [CrateInfo]),
    "keeps_tests": attr.bool(doc = "Whether it is another target's NAME.tests."),
    "proves_on_build": attr.bool(doc = "If False, only a theorem_test or a verdict checks its proofs.", default = True),
    "root": attr.label(doc = "The file of its root module.", allow_single_file = [".rs", ".rt"], mandatory = True),
    "srcs": attr.label_list(doc = "All its source files, and those that they include.", allow_files = True),
    "with_tests": attr.label(doc = "Its NAME.tests, which is proved with it."),
}

# `fuel` is only for the dev build that a program is linked from, and NAME.tests isn't in the program.
_NOT_SHARED = ["fuel", "with_tests"]

# The executable's default sizes in bytes. They are strings, since Bazel's integer attributes have 32 bits.
_RUNTIME_CONFIG = {
    "foreign_stack": attr.string(doc = "How much stack foreign code can count on."),
    "stack_size": attr.string(doc = "The stack size to use when `ulimit -s` is too large."),
    "table_space": attr.string(doc = "Room for the tables that generic code builds."),
}

_library = rule(implementation = _library_impl, attrs = _ATTRIBUTES)
_binary = rule(
    implementation = _binary_impl,
    attrs = _ATTRIBUTES | _RUNTIME_CONFIG | _LEVEL | _FALLBACK | {
        "same_crate_as": attr.label(doc = "Only for our own tests: the same crate as another program, whose code and proof this one takes. It has its own verdict, and only that may differ, as for another code generator.", providers = [_ProgramInfo]),
        "twins": attr.string_dict(doc = "Only for our own tests: the names of the programs that have this one as `same_crate_as`, each with the options for how it is built. With `--define=twins=together`, this one's verdict makes them too."),
        "whole_crates": attr.bool(doc = "Whether its verdict takes all of the `sliced` crates below it too, and not only what it reaches. NAME.verdict.left_out then lists what the crates' theorems leave out."),
        "_twins": attr.label(default = "//bazel:twins"),
    },
    executable = True,
)
_crate_test = rule(
    implementation = _test_impl,
    attrs = {
        "crate": attr.label(providers = [CrateInfo]),
        "data": attr.label_list(doc = "Files that the tests read.", allow_files = True),
        "harness": attr.label(executable = True, cfg = "target"),
        "io_harness": attr.label(executable = True, cfg = "target"),
        "proved": attr.bool(default = True),
        "unchecked": attr.bool(),
        "_runner": attr.label(default = "//bazel:run_tests.sh", allow_single_file = True),
    },
    test = True,
)

_dev = rule(implementation = _dev_impl, attrs = _ATTRIBUTES, executable = True)
_shims = rule(implementation = _shims_impl, attrs = _ATTRIBUTES)
_imports = rule(implementation = _imports_impl, attrs = _LINK_ATTRIBUTES)
_hosted_binary = rule(
    implementation = _hosted_binary_impl,
    attrs = _LINK_ATTRIBUTES | _RUNTIME_CONFIG | _IMAGE,
    executable = True,
)
_conditional_binary = rule(
    implementation = _conditional_binary_impl,
    attrs = _LINK_ATTRIBUTES | _FALLBACK | _RUNTIME_CONFIG | PROOF_ATTRIBUTES | _IMAGE,
    executable = True,
)

def _root(stem, kwargs):
    if "root" in kwargs:
        return kwargs["root"]

    found = native.glob([stem + ".rs", stem + ".rt"], allow_empty = True)
    if len(found) > 1:
        fail("there is both a %s and a %s, so remove one or set `root`" % tuple(found))
    return found[0] if found else stem + ".rt"

def _check_proofs_folder():
    """A review may skip proofs/ and most of lemmas/, so they may hold nothing that a build would run."""
    others = native.glob(["lemmas/**", "proofs/**"], exclude = ["**/*.antt"], allow_empty = True)
    others += native.subpackages(include = ["lemmas", "lemmas/**", "proofs", "proofs/**"], allow_empty = True)
    if others:
        fail("proofs/ and lemmas/ may have only .antt files, and no package, but there is %s" % others[0])

def _defaults(root, deps, uses_core):
    _check_proofs_folder()
    return {
        "deps": ([Label("//library/core")] if uses_core else []) + deps,
        "proofs": native.glob(["proofs/**/*.antt"], allow_empty = True),
        "root": root,
        "specs": native.glob(["specs/**/*.antt", "lemmas/**/*.antt"], allow_empty = True),
        "srcs": native.glob(["src/**"], allow_empty = True),
        "visibility": visible_by_default(),
    }

def _export_files(name):
    """NAME_files is the crate's own files, for a test that builds an edited copy."""
    native.filegroup(
        name = name + "_files",
        srcs = native.glob(["BUILD.bazel", "src/**", "specs/**", "lemmas/**", "proofs/**"], allow_empty = True),
        visibility = visible_by_default(),
    )

def _add_dev(name, attributes):
    """NAME.dev rechecks a proved crate as it is edited."""
    if attributes.get("proved", True) and "." not in name.removesuffix(".tests"):
        _dev(name = name + ".dev", tags = ["manual"], **_among(attributes, _ATTRIBUTES))

def _among(attributes, keys):
    return {key: it for key, it in attributes.items() if key in keys}

def _with_tests(name, test_deps, unproved_tests, attributes):
    """Declares NAME.tests, and returns the crate's attributes with it."""
    own = _among(attributes, _ATTRIBUTES.keys() + ["testonly", "visibility"]) | {
        "deps": attributes["deps"] + test_deps,
        "keeps_tests": True,
        "sliced": False,
        "tags": ["manual"],
        "unproved": attributes.get("unproved", []) + unproved_tests,
    }
    _library(name = name + ".tests", **own)
    _add_dev(name + ".tests", own)
    return attributes | {"keeps_tests": False, "with_tests": name + ".tests"}

def _add_verdict(name, attributes):
    """NAME_verdict is an empty program that links all of a proved library, for ../verdict.sh."""
    if not attributes.get("proved", True) or "." in name:
        return
    root = Label("//bazel/harness:empty.rt")
    own = _among(attributes, ["axioms", "logic", "processor", "testonly", "visibility"])

    # A program gets its allocator from `std` only if it names that itself, so this one names all that the library does.
    deps = attributes["deps"] + [name]
    _binary(name = name + "_verdict", root = root, srcs = [root], deps = deps, tags = ["manual"], whole_crates = True, **own)

def _identifier(name):
    """A foreign crate is named after its target, so that can't have a dot."""
    return name.replace(".", "_")

def _with_shims(name, cc_deps, rust_deps, attributes):
    if cc_deps == None and rust_deps == None:
        return attributes

    _shims(name = name + ".shims", **attributes)
    shims = _identifier(name) + "_shims"
    compile_shims(shims, name + ".shims", cc_deps, rust_deps)
    return attributes | {"shims": shims}

def _sizes(stack_size, table_space, foreign_stack):
    return {
        "foreign_stack": str(foreign_stack) if foreign_stack else None,
        "stack_size": str(stack_size) if stack_size else None,
        "table_space": str(table_space) if table_space else None,
    }

def rattle_library(name, deps = [], cc_deps = None, rust_deps = None, uses_core = True, test_deps = [], unproved_tests = [], **kwargs):
    """A crate that others can depend on, made of its package's src/, specs/, lemmas/ and proofs/.

    A crate with `extern` blocks gives the libraries that define their items, in `cc_deps` or `rust_deps`.
    An empty list is enough for libc, and for a `rust_path` in `std`.

    `test_deps` has the crates that only its tests name, and `unproved_tests` is like `unproved`, for modules that only tests have.
    If it is proved, NAME_verdict is an empty program that links all of it. It gets no verdict if a crate has foreign code.

    A target can have other files for it, and more that it needs. The target's table says so (../targets/all.bzl), not the crate.
    """
    _export_files(name)
    attributes = with_files_instead(name, _defaults(_root("src/lib", kwargs), deps, uses_core) | kwargs)
    _add_dev(name, attributes)
    _add_verdict(name, attributes)
    _library(name = name, **_with_tests(name, test_deps, unproved_tests, _with_shims(name, cc_deps, rust_deps, attributes)))

def rattle_binary(name, deps = [], cc_deps = None, rust_deps = None, axioms = [], stack_size = 0, table_space = 0, foreign_stack = 0, test_deps = [], unproved_tests = [], uses_core = True, **kwargs):
    """A crate with a `main`, linked into a Linux executable.

    The sizes are in bytes, and 0 means the compiler's default.

    With `cc_deps` or `rust_deps`, libc starts it, and its verdict is conditional. `axioms` has the crates, functions or
    modules, as `app::ffi::*`, whose foreign contracts that may assume, and NAME.verdict.axioms lists each one.
    Any program's `axioms` may also have the logic's, like `Prim.Axiom.lem`, which that file lists too.

    With `uses_core = False` it can name nothing of `core`, as for a library. What takes a lang item, like `==`, a closure or
    a slice, is then refused with "this needs the lang item". Its goals get a tactic only if its `proofs/Lib.antt` exports a
    `default_tactic`. Its verdict takes a fraction of the time, so this suits a test.
    """
    _export_files(name)
    if kwargs.get("same_crate_as") and (test_deps or unproved_tests):
        fail("%s takes its tests from %s, so it has no use for `test_deps` or `unproved_tests`" % (name, kwargs["same_crate_as"]))
    of_logic, foreign = [it for it in axioms if "." in it], [it for it in axioms if "." not in it]
    attributes = _defaults(_root("src/main", kwargs), deps, uses_core) | kwargs | {"axioms": of_logic}
    _add_dev(name, attributes)
    config = _sizes(stack_size, table_space, foreign_stack)
    if cc_deps == None and rust_deps == None:
        if foreign_stack or foreign:
            fail("%s calls no foreign code, so it has no use for `foreign_stack` or foreign `axioms`" % name)
        _binary(name = name, **(_with_tests(name, test_deps, unproved_tests, attributes) | config))
        return

    if attributes.get("proved", True) != bool(foreign):
        fail("%s calls foreign code, so it needs either foreign `axioms` or `proved = False`" % name)

    crate = name + ".crate"
    level = {key: attributes.pop(key) for key in _LEVEL if key in attributes} | _among(attributes, _FUEL)

    # Each crate builds its own objects, so only a verdict can take these.
    fallback, profile = attributes.pop("fallback", True), attributes.pop("profile", None)
    if profile and not foreign:
        fail("%s calls foreign code and isn't proved, so nothing would read its `profile`" % name)
    common = {key: attributes[key] for key in ["tags", "threads", "unchecked", "visibility"] if key in attributes}

    _library(name = crate, **_with_tests(name, test_deps, unproved_tests, _with_shims(name, cc_deps, rust_deps, attributes)))

    # A verdict does its own optimizing.
    _imports(name = name + ".imports", crate = crate, **(common | ({"unchecked": True} if foreign else level)))
    image = _identifier(name) + "_image"
    link_image(image, crate, name + ".imports")
    library = _identifier(name) + "_library"
    link_library(library, crate, name + ".imports")
    common |= {
        "image": where_it_runs(lambda it: None, image),  # only Linux has one
        "library": where_it_is_made(lambda it: library, None),
    }
    if foreign:
        proving = _among(attributes, ["large", "logic", "proof_megabytes"])
        _conditional_binary(name = name, axioms = axioms, crate = crate, fallback = fallback, profile = profile, **(common | level | config | proving))
    else:
        _hosted_binary(name = name, crate = crate, **(common | level | config))

def rattle_exports(name, crate, tags = [], **kwargs):
    """A C library with the functions that `crate` and the crates below it export.

    It has only their names. An executable or a shared object that links it is an image for `rattle_join`.
    """
    _imports(name = name + ".imports", crate = crate, tags = tags)
    image_library(name, crate, name + ".imports", tags = tags, **kwargs)

def rattle_join(name, crate, image, stack_size = 0, table_space = 0, foreign_stack = 0, tags = [], **kwargs):
    """Adds a crate's code to an image that links its `rattle_exports`. No verdict covers the result."""
    _hosted_binary(name = name, crate = crate, image = image, tags = tags, **(_sizes(stack_size, table_space, foreign_stack) | kwargs))

def _harness(name, root, with_tests, proofs, attributes):
    sources = [root, Label("//bazel/harness:protocol.rt")]
    rattle_binary(name, [with_tests, Label("//library/std")], root = root, srcs = sources, specs = [], proofs = proofs, **attributes)

def rattle_test(name, crate, **kwargs):
    """Runs a crate's #[test] functions, which find the files of `data` by their paths in the workspace.

    NAME_harness is their executable, a `rattle_binary` that takes all but a test's own arguments. It gets a
    verdict, so if a test or the crate is unproved, this has to say `proved = False`. It needs the crate's
    `processor` and `axioms` too.
    NAME_io_harness is the same, for the tests that have `io` clauses. With none, it may be an empty file.
    """
    label = native.package_relative_label(crate)
    with_tests = label.same_package_label(label.name + ".tests")

    own = {key: kwargs.pop(key) for key in ["args", "data", "flaky", "size", "timeout"] if key in kwargs}
    harness, io_harness = _identifier(name) + "_harness", _identifier(name) + "_io_harness"
    _harness(harness, Label("//bazel/harness:plain.rt"), with_tests, [], kwargs)
    _harness(io_harness, Label("//bazel/harness:with_io.rt"), with_tests, [Label("//bazel/harness:proofs/Lib.antt")], kwargs)
    own |= {key: kwargs[key] for key in ["proved", "unchecked"] if key in kwargs}
    tags = {it: None for it in ["runs_program"] + kwargs.get("tags", [])}.keys()
    _crate_test(name = name, crate = with_tests, harness = harness, io_harness = io_harness, tags = tags, **own)
