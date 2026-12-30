# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: `keep` for trials and `share` for test jobs that compare with fresh proofs.

"""Takes the logic's and the library's proof results from a release, in place of checking them.

With `--define checked=take`, each of their steps copies its outputs from build/checked, which is
trusted. With `--define checked=record`, each runs as usual and also packs them. With `--define checked=keep`, each step
takes them if they are there, and otherwise runs and packs them (../../tools/ci/kept_proofs.py). That mode also keeps
the theorem step of a large compiler crate. In a run of all tests `share` works like `keep` for the library
and logic alone. One part makes both afresh to compare.
The ARM64 proof jobs can use `targets` to keep compressed contracts, typing and theorem results.
In that mode the logic, tests and verdicts are always fresh. The x86-64 test parts use
`compiler` to keep compressed compiler theorems, or `compiler+share` to use `share` for the
library as well. Their inputs and records stay separate. Otherwise this does nothing.
"""

CHECKED_ATTRIBUTES = {
    "_checked": attr.label(default = "//:checked"),
    "_compiler_theorems": attr.label(default = "//:compiler_theorems"),
    "_checked_script": attr.label(default = "//bazel:checked.sh", allow_single_file = True),
}

def _is_released(label):
    # Building a program also proves NAME.tests of each crate below it.
    is_library = label == Label("//library/%s:%s" % (label.name.removesuffix(".tests"), label.name))
    return is_library or label in [Label("//bazel:checked_logic"), Label("//bazel:checked_linux_logic")]

def _as_file(ctx, files, **kwargs):
    return ctx.actions.args().add_all(files, **kwargs).use_param_file("%s", use_always = True).set_param_file_format("multiline")

def actions_for(ctx, extension = None):
    """Gives `ctx.actions`, or a stand-in whose `run` and `run_shell` go through checked.sh."""
    mode = ctx.var.get("checked", "off")
    if mode not in ["off", "record", "take", "keep", "share", "targets", "compiler", "compiler+share"]:
        fail("--define checked has to be off, record, take, keep, share, targets, compiler or compiler+share")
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
    if mode == "targets":
        if extension not in ["contracts", "typing", "theorem"] or ctx.label.repo_name != Label("//:checked").repo_name:
            return ctx.actions
    elif not compiler and (mode in ["off", "compiler"] or not (large or _is_released(ctx.label))):
        return ctx.actions

    def run_shell(command, tools, arguments, inputs, outputs, progress_message, **kwargs):
        # A release has only the theorem of NAME.tests, and not the steps that running its tests adds.
        if ctx.label.name.endswith(".tests") and outputs[0].extension != "theorem":
            ctx.actions.run_shell(command = command, tools = tools, arguments = arguments, inputs = inputs, outputs = outputs, progress_message = progress_message, **kwargs)
            return

        # Other proof steps use the outputs alone. Tests of the individual .oantt files
        # need a fresh build or `record` (NEED_MODULES in tools/ci/tests.py).
        results = _as_file(ctx, [file for file in outputs if file.extension != "cache"], expand_directories = False)
        environment = json.encode(kwargs.get("env", {}))
        words = ["--compress"] if compiler or mode == "targets" else []
        words += [ctx.bin_dir.path, ctx.label.repo_name, tools[0].path, _as_file(ctx, inputs), results, environment, command]
        folder = "/build/compiler-theorems" if compiler else "/build/checked"
        words += ["" if mode == "record" else (ctx.label.workspace_root or ".") + folder]
        others = [] if mode == "record" else (ctx.files._compiler_theorems if compiler else ctx.files._checked)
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
