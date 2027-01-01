# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: an interpreter_test can try many seeds, and an error test can name
# its edition, and what a program says that runs out of something is checked, and an errors
# test can have module files or be of a crate that nothing proves, and can run the step for the MIR,
# and a theorem_test can prove all crates below its own, and a limit on address space works on macOS too,
# and a program is proved once for all code generators, can be tested before that, and with --define=twins=together is
# checked once for all of them too, and a test with a loopback takes less of a processor,
# and other rules can compile a program early.

"""Rules for testing the compiler on whole programs."""

load("//bazel:limits.bzl", "LIMIT_ATTRIBUTES", "limit_words")
load("//bazel:proofs.bzl", "ProofInfo")
load("//bazel:malloc.bzl", "MALLOC_TUNING")
load("//bazel:rules.bzl", "CrateInfo", "VerdictInfo", "rattle_binary", "rattle_join")

# The statuses that a shell reports for a program that dies of SIGILL and of SIGTRAP.
PANICKED = 132
OVERFLOWED = 133

def _script(ctx, text, files, program = None):
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, "#!/bin/sh\n" + text, is_executable = True)
    runfiles = ctx.runfiles(files)
    if program:
        # On a Mac it may have a library.
        runfiles = runfiles.merge(program[DefaultInfo].default_runfiles)
    return [DefaultInfo(executable = script, runfiles = runfiles)]

_SIGNAL = """ &
while [ ! -s $TEST_TMPDIR/output ] && kill -0 $!; do sleep 0.01; done
kill -{} $!
wait $!"""

# macOS counts about 400 GB for each process before it does anything, and refuses a limit below that. So the shell looks for
# the largest one that is refused, to 1 MiB, and a test's limit comes on top. In Bazel's sandbox `ps` can't tell. A shell with
# a limit just above what it uses can crash. So a subshell sets each, and any status but 3 says that it could.
_FIND_USED = """
used=0 step=$((1 << 40))
while [ $step -gt 512 ]; do
  (ulimit -S -v $((used + step)) || exit 3)
  [ $? != 3 ] || used=$((used + step))
  step=$((step / 2))
done 2> /dev/null
"""

# A program may end with any status, so one that a refused limit gave could pass for the program's. This ends the whole script.
_LIMIT = "ulimit %s || { kill -9 $$; exit; }\n"

def _limits(ctx):
    """What finds out how much address space a shell uses, if a limit needs that, and what sets the limits."""
    limits = ctx.attr.ulimits
    if not ctx.attr.finds_used or not [it for it in limits if it.startswith("-v ")]:
        return "", "".join([_LIMIT % limit for limit in limits])
    limits = ["-v $((used + %s))" % it.removeprefix("-v ") if it.startswith("-v ") else it for it in limits]
    return _FIND_USED, "".join([_LIMIT % limit for limit in limits])

def _program_of(ctx):
    """The program that a test runs, and what else it brings.

    That is the verdict's. With --define=programs=early it is compiled before anything is proved, so its test needs no proof
    and shows none. That file can differ from the verdict's, so only a run without this option tests the proved program.
    """
    if not ctx.attr.before_proofs or VerdictInfo not in ctx.attr.program:
        return ctx.executable.program, ctx.attr.program
    return compile_early(ctx, ctx.attr.program[VerdictInfo]), None

def compile_early(ctx, info):
    """Compiles a program before anything is proved, from what its verdict compiles. Only a comparison of the two files makes a
    test of this one say something of the other."""
    early = ctx.actions.declare_file(ctx.label.name + ".early")
    arguments = ctx.actions.args().add("verdict").add_all(info.words).add("--threads", 2).add("--output", early)
    arguments.add_all(info.hints, before_each = "--bodies").add_all(info.bodies)

    # The step has the test's tags too, and Bazel refuses two that say how much of a processor it takes.
    processors = {} if [it for it in ctx.attr.tags if it.startswith(("cpu:", "resources:cpu:"))] else {"cpu:2": ""}
    ctx.actions.run(
        executable = ctx.executable.before_proofs,
        arguments = [arguments],
        inputs = depset(info.hints + info.bodies + info.others),
        outputs = [early],
        env = MALLOC_TUNING,
        execution_requirements = processors | {"resources:memory:1000": ""},
        mnemonic = "RattleEarly",
        progress_message = "Compiling %{label} before its proofs",
    )
    return early

def _run_test_impl(ctx):
    program, brings = _program_of(ctx)
    find_used, limits = _limits(ctx)

    # In a subshell, since a shell's own report of a signal may follow the redirections of the command that it ran. The limits
    # hold only there, so the script's own tools don't run under them.
    text = """{find_used}
({limits}{variables}exec {program} {arguments} < {input} > $TEST_TMPDIR/output{errors}){signal}
status=$?
echo "exited with $status"
[ $status = {status} ] && cmp {output} $TEST_TMPDIR/output{same_errors}
""".format(
        find_used = find_used,
        limits = limits,
        variables = "".join(["%s='%s' " % it for it in ctx.attr.variables.items()]),
        program = program.short_path,
        arguments = " ".join(["'%s'" % word for word in ctx.attr.arguments]) or "$TEST_TMPDIR",
        input = ctx.file.input.short_path if ctx.file.input else "/dev/null",
        output = ctx.file.output.short_path if ctx.file.output else "/dev/null",
        errors = " 2> $TEST_TMPDIR/errors" if ctx.file.errors else "",
        # Two threads may both say why the program ends.
        same_errors = " && uniq $TEST_TMPDIR/errors | cmp %s -" % ctx.file.errors.short_path if ctx.file.errors else "",
        signal = _SIGNAL.format(ctx.attr.signal) if ctx.attr.signal else "",
        status = ctx.attr.status,
    )
    return _script(ctx, text, [program] + ctx.files.input + ctx.files.output + ctx.files.errors, brings)

_run_test = rule(
    implementation = _run_test_impl,
    attrs = {
        "arguments": attr.string_list(),
        "before_proofs": attr.label(doc = "What compiles the program before it is proved, if the test doesn't wait for that.", executable = True, cfg = "target"),
        "errors": attr.label(allow_single_file = True),
        "finds_used": attr.bool(doc = "Whether a limit on address space comes on top of what the shell uses."),
        "input": attr.label(allow_single_file = True),
        "output": attr.label(allow_single_file = True),
        "program": attr.label(executable = True, cfg = "target"),
        "signal": attr.string(),
        "status": attr.int(),
        "ulimits": attr.string_list(),
        "variables": attr.string_dict(),
    },
    test = True,
)

_SEEDS_AT_ONCE = 4

# The script runs itself with each seed. One that ends with 255 stops `xargs`.
_EACH_SEED = """
if [ $# = 0 ]; then
    seq 0 {last} | xargs -P {at_once} -I SEED sh -c '
        "$0" SEED > $TEST_TMPDIR/logSEED 2>&1 && exit
        echo "seed SEED, again: bazel test --test_output=errors --test_arg=SEED {label}" >> $TEST_TMPDIR/logSEED
        cat $TEST_TMPDIR/logSEED
        exit 255' "$0" && [ -s $TEST_TMPDIR/outcome{last} ]
    exit
fi
"""

def _interpreter_test_impl(ctx):
    rattle, mir = ctx.executable._rattle, ctx.attr.program[CrateInfo].mir.to_list()
    text = """
{rattle} interpret --crate-name {name} --output $TEST_TMPDIR/outcome$1 ${{1:+--seed $1}} {limits} {mir} > $TEST_TMPDIR/output$1 || exit
cat $TEST_TMPDIR/outcome$1
head -n 1 $TEST_TMPDIR/outcome$1 | grep -qx '{outcome}' && cmp {output} $TEST_TMPDIR/output$1
""".format(
        rattle = rattle.short_path,
        name = ctx.attr.program.label.name,
        limits = " ".join(limit_words(ctx)),
        mir = " ".join([file.short_path for file in mir]),
        outcome = "aborted.*" if ctx.attr.status in (PANICKED, OVERFLOWED) else "returned %d" % ctx.attr.status,
        output = ctx.file.output.short_path if ctx.file.output else "/dev/null",
    )
    if ctx.attr.seeds:
        label = "//%s:%s" % (ctx.label.package, ctx.label.name)
        text = _EACH_SEED.format(last = ctx.attr.seeds - 1, at_once = _SEEDS_AT_ONCE, label = label) + text
    return _script(ctx, text, [rattle] + mir + ctx.files.output)

interpreter_test = rule(
    implementation = _interpreter_test_impl,
    attrs = LIMIT_ATTRIBUTES | {
        "output": attr.label(allow_single_file = True),
        "program": attr.label(providers = [CrateInfo]),
        "seeds": attr.int(doc = "Runs the program with each seed below this. With 0, it runs once, with the default seed."),
        "status": attr.int(),
        "_rattle": attr.label(default = "//bazel:rattle", executable = True, cfg = "target"),
    },
    test = True,
)

def _theorem_test_impl(ctx):
    proof = ctx.attr.crate[ProofInfo]
    checks = [proof.checks] + ([proof.theorems] if ctx.attr.whole else [])
    return _script(ctx, "test -s %s\n" % proof.theorem.short_path, [proof.theorem]) + [OutputGroupInfo(_validation = depset(transitive = checks))]

_theorem_test = rule(
    doc = "Proves a crate without building its code.",
    implementation = _theorem_test_impl,
    attrs = {
        "crate": attr.label(providers = [ProofInfo]),
        "whole": attr.bool(doc = "Whether it also proves each crate below that has `proves_on_build = False`."),
    },
    test = True,
)

def theorem_test(name, tags = [], **kwargs):
    """Proves a crate without building its code. With `whole`, it proves all crates below it too, for this target."""
    _theorem_test(name = name, tags = tags, **kwargs)

def _verdict_test_impl(ctx):
    program = ctx.executable.program
    return _script(ctx, "test -s %s\n" % program.short_path, [program])

_verdict_test = rule(
    implementation = _verdict_test_impl,
    attrs = {"program": attr.label(executable = True, cfg = "target")},
    test = True,
)

def verdict_test(name, program, tags = [], **kwargs):
    """Gets the verdict of a program that is declared above it, without running the program."""
    declared = native.existing_rule(program.removeprefix(":"))
    if declared["kind"] == "_hosted_binary" or not declared.get("proved", True):
        fail("%s isn't proved" % program)
    _verdict_test(name = name, program = program, size = "small", tags = tags, **kwargs)

# These wait for sockets nearly all of the time. Four fit on one processor, if `--jobs` lets as many run.
_LOOPBACK_TAGS = ["manual", "needs_loopback", "runs_program", "resources:cpu:0.25"]

def program_test(name, status = 0, input = None, output = None, interpret = True, seeds = 0, optimize_too = False, loopback = False, ulimits = ["-s 8192"], arguments = [], variables = {}, signal = None, said = "//tests:ran_out.txt", **kwargs):
    """Builds the program NAME. NAME_test runs it on these arguments, or else on a scratch directory, with
    these `ulimit` options and environment variables, and checks its status and output.

    NAME_interpreter_test runs the program's MIR instead, unless it has an input. With `seeds`, it does so with each
    seed below that number, and so in as many orders of its threads.
    NAME.baseline is the same program from the baseline generator, and it has a test too.
    A program with `o3` or `baseline` has no such twin.
    The twins differ only in the code generator. So they take NAME's proof, unless they call foreign code.
    With `--define=twins=together`, NAME's verdict makes their executables too, and checks the program once.
    With `optimize_too`, NAME.o3 and NAME.o3_crates are built at O3, as one program and crate by crate.
    A verdict, or a build at O3, fails if its first try does.
    With `loopback`, its tests need a network of their own, so they run only when named.
    So do those of a program that names a `processor`, which the machine may lack.
    With a `signal`, they send the program that one once it has printed something.
    An unproved program that is `OVERFLOWED` has to say what is in `said` on standard error, and a proved one says nothing.
    """
    errors = None
    if status == OVERFLOWED:
        errors = "//tests:silent.txt" if kwargs.get("proved", True) else said
    twins = {}
    if not kwargs.get("o3") and not kwargs.get("baseline"):
        twins[name + ".baseline"] = ("--baseline", {"baseline": True})
    if optimize_too:
        twins[name + ".o3"] = ("-O3 --whole-program --no-fallback", {"fallback": False, "o3": True, "whole_program": True})
        twins[name + ".o3_crates"] = ("-O3 --no-fallback", {"fallback": False, "o3": True, "whole_program": False})

    shares_proof = kwargs.get("cc_deps") == None and kwargs.get("rust_deps") == None
    shared = {"twins": {twin: words for twin, (words, _) in twins.items()}} if shares_proof and kwargs.get("proved", True) else {}
    rattle_binary(name = name, **({"fallback": False} | kwargs | shared))
    kwargs.pop("fuel", None)
    if shares_proof:
        kwargs["same_crate_as"] = name
        kwargs.pop("test_deps", None)
        kwargs.pop("unproved_tests", None)
    for twin, (_, level) in twins.items():
        rattle_binary(name = twin, **(kwargs | level))
    programs = [name] + list(twins)
    for program in programs:
        _run_test(
            name = program + "_test",
            program = program,
            status = status,
            input = input,
            output = output,
            errors = errors,
            before_proofs = select({Label("//tests/before_proofs:is_wanted"): Label("//tests/before_proofs"), "//conditions:default": None}),
            finds_used = select({Label("//targets:macos"): True, "//conditions:default": False}),
            ulimits = ulimits,
            arguments = arguments,
            variables = variables,
            signal = signal,
            size = "small",
            tags = _LOOPBACK_TAGS if loopback else ["manual", "needs_processor", "runs_program"] if kwargs.get("processor") else kwargs.get("tags", []) + ["runs_program"],
        )
    if interpret and not input:
        interpreter_test(
            name = name + "_interpreter_test",
            program = name,
            status = status,
            output = output,
            seeds = seeds,
            tags = ["cpu:%d" % _SEEDS_AT_ONCE] if seeds else [],
        )

def joined_test(name, status = 0, **kwargs):
    """Joins a library to an image that has a foreign `main`. NAME_test runs that, as for a program."""
    rattle_join(name = name, **kwargs)
    _run_test(name = name + "_test", program = name, status = status, size = "small", tags = ["runs_program"])

def _imports_test_impl(ctx):
    files = [file for file in ctx.attr.crate[CrateInfo].objects.to_list() if file.owner == ctx.attr.crate.label]
    text = "grep -q '{has}' {object} && ! grep -q '{lacks}' {object}\n".format(
        has = ctx.attr.has,
        lacks = ctx.attr.lacks,
        object = files[0].short_path,
    )
    return _script(ctx, text, files)

_imports_test = rule(
    implementation = _imports_test_impl,
    attrs = {
        "crate": attr.label(providers = [CrateInfo]),
        "has": attr.string(mandatory = True),
        "lacks": attr.string(mandatory = True),
    },
    test = True,
)

def imports_test(**kwargs):
    """Checks that some symbol in a crate's object matches `has`, and none matches `lacks`."""
    _imports_test(**dict(kwargs, size = "small"))

def _errors_test_impl(ctx):
    interfaces = [dep[CrateInfo].interface for dep in ctx.attr.deps]
    layouts = [dep[CrateInfo].codegen_interface for dep in ctx.attr.deps if ctx.attr.const_eval]
    rattle, source, expected = ctx.executable._rattle, ctx.file.src, ctx.file.expected

    step = ctx.attr.step or ("object --baseline" if ctx.attr.const_eval else "interface")
    words = ["$root/" + rattle.short_path, step, "--crate-name app", "--output /dev/null"]
    words += [] if interfaces else ["--library-crates app"]
    words += ["--interface $root/" + interface.short_path for interface in interfaces]
    words += ["--codegen-interface $root/" + file.short_path for file in layouts]
    words += ["--edition app/" + ctx.attr.crate_edition] if ctx.attr.crate_edition else []
    words += ["--proved"] if ctx.attr.proved else []
    text = """
root=$PWD
cd "$(dirname {source})"
{command} "$(basename {source})" 2> $TEST_TMPDIR/errors
[ $? = 1 ] && diff -u $root/{expected} $TEST_TMPDIR/errors
""".format(command = " ".join(words), source = source.short_path, expected = expected.short_path)
    return _script(ctx, text, [rattle, source, expected] + ctx.files.modules + interfaces + layouts)

_errors_test = rule(
    implementation = _errors_test_impl,
    attrs = {
        "const_eval": attr.bool(default = True),
        "crate_edition": attr.string(),
        "deps": attr.label_list(providers = [CrateInfo]),
        "expected": attr.label(allow_single_file = True),
        "modules": attr.label_list(allow_files = [".rs", ".rt"]),
        "proved": attr.bool(default = True),
        "src": attr.label(allow_single_file = [".rs", ".rt"]),
        "step": attr.string(),
        "_rattle": attr.label(default = "//bazel:rattle", executable = True, cfg = "target"),
    },
    test = True,
)

def errors_test(**kwargs):
    """Checks that compiling `src` fails, and prints exactly `expected`."""
    _errors_test(**dict(kwargs))
