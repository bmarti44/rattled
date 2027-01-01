# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: `keep` for trials, `share` for test jobs that compare with fresh proofs, and `run` for
# jobs that hand each other the steps they made in the same run. In jobs that compare, each proof step leaves a receipt.
# One of two jobs that make the same theorem can leave out the files of its modules.

"""Takes the logic's and the library's proof results from a release, in place of checking them.

With `--define checked=take`, each of their steps copies its outputs from build/checked, which is
trusted. With `--define checked=record`, each runs as usual and also packs them. With `--define checked=keep`, each step
takes them if they are there, and otherwise runs and packs them (../../tools/ci/kept_proofs.py). That mode also keeps
the theorem step of a large compiler crate. In a run of all tests `share` works like `keep` for the library
and logic alone. One part makes both afresh to compare.
The ARM64 proof jobs can use `targets` to keep compressed contracts, typing and theorem results.
In that mode the logic, tests and verdicts are always fresh. The x86-64 test parts use
`compiler` to keep compressed compiler theorems, or `compiler+share` to use `share` for the
library as well. Their inputs and records stay separate.
With `run` the contracts, typing and theorem steps of every crate take what another job of the same run made
(../../tools/ci/shares.py). Each step has a folder of its own in build/run-steps, and only the files in it are inputs. So
steps that this job made itself stay as they are when those of other jobs arrive. With `--define shared=//A:B,//C:D` too,
only the steps of these crates do. All others run as with `off`, which saves reading every input once more for the key.
With `--define unfiled=//A:B,//C:D` besides, the theorem steps of these leave no files of the modules that antt checked. Another
job of the run has to make them with these files, so the key doesn't tell, but the receipt does (checked.sh).
With `--define begun=FOLDER`, an absolute path, each proof step leaves a receipt there when it begins, ends or takes its
outputs, also one without a key (../../tools/ci/receipts.py). `note` is `off` for a job that wants only those.
With `--define both_ways=0` or `1` and `--define questions=FOLDER`, each step asks AnTT a second time, by the bytes of its
question, and fails if the two differ. That changes no output, so it is in no step's key. In FOLDER each check says how it was
answered. With `--define asked_once=//A:B,//C:D` too, the steps of these targets ask only as usual, since another job compares
them. Nothing but a comparison of the two ways asks for this (../../tools/ci/both_ways.py).
Otherwise this does nothing.
"""

# The steps whose outputs several jobs make and can compare. A verdict isn't one, since a step can make those of several
# executables, and the jobs don't group them alike.
_PROOFS = ["contracts", "typing", "theorem", "linked-theorem"]

CHECKED_ATTRIBUTES = {
    "_checked": attr.label(default = "//:checked"),
    "_compiler_theorems": attr.label(default = "//:compiler_theorems"),
    "_run_steps": attr.label(default = "//:run_steps"),
    "_checked_script": attr.label(default = "//bazel:checked.sh", allow_single_file = True),
}

def _is_released(label):
    # Building a program also proves NAME.tests of each crate below it.
    is_library = label == Label("//library/%s:%s" % (label.name.removesuffix(".tests"), label.name))
    return is_library or label in [Label("//bazel:checked_logic"), Label("//bazel:checked_linux_logic")]

# What a step does with these can't change its outputs.
_NOT_IN_THE_KEY = ["RATTLED_BOTH_WAYS", "RATTLED_QUESTIONS"]

def both_ways(ctx):
    """The variables with which a step asks AnTT both ways, or none."""
    turn, folder = ctx.var.get("both_ways", "off"), ctx.var.get("questions", "")
    if turn not in ["off", "0", "1"]:
        fail("--define both_ways has to be off, 0 or 1")
    if (turn == "off") != (folder == ""):
        fail("--define both_ways=0 or 1 needs --define questions=FOLDER, and nothing else does")
    is_ours = ctx.label.repo_name == Label("//:checked").repo_name
    is_compared_elsewhere = is_ours and "//%s:%s" % (ctx.label.package, ctx.label.name) in ctx.var.get("asked_once", "").split(",")
    return {} if turn == "off" or is_compared_elsewhere else dict(zip(_NOT_IN_THE_KEY, [turn, folder]))

def _as_file(ctx, files, **kwargs):
    return ctx.actions.args().add_all(files, **kwargs).use_param_file("%s", use_always = True).set_param_file_format("multiline")

def _has_key(ctx, mode, extension):
    """Whether the step takes its outputs or records them, and so needs a key."""
    # A trial can keep the costliest step of a compiler crate. Check the contracts, types and verdict every time.
    # A release still records only the logic and the standard library and takes nothing.
    large = (
        mode == "keep" and
        extension == "theorem" and
        ctx.attr.large and
        ctx.label.repo_name == Label("//:checked").repo_name and
        ctx.label.package.startswith("compiler/") and
        not ctx.label.name.endswith(".tests")
    )
    compiler = (
        mode in ["compiler", "compiler+share"] and
        extension == "theorem" and
        ctx.label.repo_name == Label("//:checked").repo_name and
        ctx.label.package.startswith("compiler/")
    )
    if mode in ["targets", "run"]:
        if extension not in ["contracts", "typing", "theorem"] or ctx.label.repo_name != Label("//:checked").repo_name:
            return False
        own_name = "//%s:%s" % (ctx.label.package, ctx.label.name)
        if mode == "run" and "shared" in ctx.var and own_name not in ctx.var["shared"].split(","):
            return False
    elif not compiler and (mode in ["off", "note", "compiler"] or not (large or _is_released(ctx.label))):
        return False

    # A release has only the theorem of NAME.tests, and not the steps that running its tests adds.
    return extension == "theorem" or not ctx.label.name.endswith(".tests")

def _leaves_no_files(ctx, mode, extension):
    """Whether it is one of the theorem steps that --define unfiled names. Only a step with a key of `run` can be one."""
    return mode == "run" and extension == "theorem" and "//%s:%s" % (ctx.label.package, ctx.label.name) in ctx.var.get("unfiled", "").split(",")

def actions_for(ctx, extension = None):
    """Gives `ctx.actions`, or a stand-in whose `run` and `run_shell` go through checked.sh.

    Args:
      ctx: the rule's.
      extension: that of the step's first output. Without one the step checks the logic.
    """
    mode = ctx.var.get("checked", "off")
    if mode not in ["off", "note", "record", "take", "keep", "share", "targets", "compiler", "compiler+share", "run"]:
        fail("--define checked has to be off, note, record, take, keep, share, targets, compiler, compiler+share or run")
    has_key = _has_key(ctx, mode, extension)
    is_ours = ctx.label.repo_name == Label("//:checked").repo_name
    receipt = ["--begun", ctx.var["begun"]] if "begun" in ctx.var and mode != "take" else []
    if not has_key and not (receipt and is_ours and (not extension or extension in _PROOFS)):
        return ctx.actions
    compiler = mode in ["compiler", "compiler+share"] and ctx.label.package.startswith("compiler/")

    def run_shell(command, tools, arguments, inputs, outputs, progress_message, **kwargs):
        # Other proof steps use the outputs alone. Tests of the individual .oantt files
        # need a fresh build or `record` (NEED_MODULES in tools/ci/tests.py).
        results = _as_file(ctx, [file for file in outputs if file.extension != "cache"], expand_directories = False)
        if not has_key:
            words = receipt + ["--no-key", ctx.bin_dir.path, ctx.label.repo_name, "", "", results, "", command, "", ""]
            # Of an output that came from a cache there would be no receipt.
            kwargs["execution_requirements"] = kwargs["execution_requirements"] | {"no-cache": ""}
            ctx.actions.run_shell(
                command = 'exec bash %s "$@"' % ctx.file._checked_script.path,
                arguments = words + arguments,
                inputs = depset([ctx.file._checked_script], transitive = [inputs]),
                tools = tools,
                outputs = outputs,
                progress_message = progress_message,
                **kwargs
            )
            return

        environment = json.encode({name: value for name, value in kwargs.get("env", {}).items() if name not in _NOT_IN_THE_KEY})
        words = ["--compress"] if compiler or mode in ["targets", "run"] else []
        words += receipt
        words += ["--unfiled"] if _leaves_no_files(ctx, mode, extension) else []
        words += [ctx.bin_dir.path, ctx.label.repo_name, tools[0].path, _as_file(ctx, inputs), results, environment, command]
        own = "build/run-steps/%s" % outputs[0].short_path
        folder = "/" + own if mode == "run" else "/build/compiler-theorems" if compiler else "/build/checked"
        words += ["" if mode == "record" else (ctx.label.workspace_root or ".") + folder]
        if mode == "record":
            others = []
        elif mode == "run":
            others = [file for file in ctx.files._run_steps if file.short_path.startswith(own + "/")]
        else:
            others = ctx.files._compiler_theorems if compiler else ctx.files._checked
        if mode == "take":
            words += [""]
            kwargs = {"mnemonic": "RattleTake", "progress_message": progress_message.replace("Checking", "Taking")}
        else:
            suffix = ".compiler-record" if compiler else ".record"
            record = ctx.actions.declare_directory(outputs[0].basename + suffix)
            words, outputs = words + [record.path], outputs + [record]
            kwargs["progress_message"] = progress_message
            kwargs["execution_requirements"] = kwargs["execution_requirements"] | {"no-cache": ""}

        ctx.actions.run_shell(
            command = 'exec bash %s "$@"' % ctx.file._checked_script.path,
            arguments = words + arguments,
            inputs = depset([ctx.file._checked_script] + others, transitive = [inputs]),
            tools = tools,
            outputs = outputs,
            **kwargs
        )

    def run(executable, **kwargs):
        run_shell('exec %s "$@"' % executable.path, [executable], **kwargs)

    return struct(run = run, run_shell = run_shell)
