#!/usr/bin/env python3
"""Ask Bazel which actions can take or record proofs, and which ask AnTT both ways, without building a compiler or running a proof.

On Linux it also runs made-up steps through the same rule, to see what is left of one that doesn't come to an end.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pinned

RATTLE = Path(__file__).resolve().parents[2] / "rattle"
sys.path.insert(0, str(RATTLE.parent / "tools/ci"))
import kept_proofs  # noqa: E402

LARGE = "//compiler/resolve:resolve"
CORE = "//library/core:core"
LOGIC = ("//bazel:checked_logic", "//bazel:checked_linux_logic")
TARGETS = f"{LARGE} {LARGE}.tests {LARGE}_verdict //compiler/base/memo {CORE} {CORE}.tests //tests/library/whole {' '.join(LOGIC)}"


def reading(mode, file, *options):
    """The steps that have such a file as an input."""
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false"]
    command += [f"--define=checked={mode}", *options, f'inputs("{file}", set({TARGETS}))']
    graph = json.loads(subprocess.check_output(command, cwd=RATTLE))
    labels = {target["id"]: target["label"] for target in graph.get("targets", [])}
    return [(labels[action["targetId"]], action["mnemonic"]) for action in graph.get("actions", [])]


def check_arrival():
    """What another job made is an input of that step alone. Otherwise this job would run its own steps again."""
    entry = RATTLE / "build/run-steps/library/core/core.contracts" / f"{'0' * 64}.tar"
    if (RATTLE / "build/run-steps").exists():
        sys.exit("error: this needs a checkout without rattle/build/run-steps")
    entry.parent.mkdir(parents=True)
    try:
        entry.write_bytes(b"")
        steps = reading("run", "build/run-steps/.*")
        outside = reading("run", "build/run-steps/.*", f"--define=shared={LARGE}")
    finally:
        shutil.rmtree(RATTLE / "build/run-steps")
    if steps != [(CORE, "RattleContracts")]:
        sys.exit(f"error: contracts of {CORE} that arrive are an input of {steps}")
    if outside:
        sys.exit(f"error: contracts of {CORE} that arrive are an input of {outside}, though only {LARGE} is shared")
    print("a step that arrives is an input of that step alone, and of none if its crate isn't shared")


def check_shared():
    """The test parts name the crates whose steps they hand each other. A name that is no crate changes nothing."""
    for named, crates in (((LARGE, CORE), (LARGE, CORE)), ((CORE + "s", "//library/cores:core"), ()), ((), ())):
        steps = reading("run", "bazel/checked[.]sh$", f"--define=shared={','.join(named)}")
        expected = [(label, "Rattle" + kind) for label in crates for kind in ("Contracts", "Theorem", "Typing")]
        if sorted(steps) != sorted(expected):
            sys.exit(f"error: with shared={named} expected {expected} to use checked.sh, got {steps}")
        print(f"checked=run with shared={named} uses checked.sh for {steps}")


ASKING = ("RATTLED_BOTH_WAYS", "RATTLED_QUESTIONS")


def proof_steps(*options):
    """By all else that Bazel gives a proof step: the values of these two variables, the memory that it reserves, and its target."""
    query = f'mnemonic("Rattle(Contracts|Theorem|Typing|Verdict|Logic)", set({TARGETS}))'
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=jsonproto", "--include_param_files"]
    ended = subprocess.run([*command, "--define=checked=run", *options, query], cwd=RATTLE, text=True, capture_output=True)
    if ended.returncode:
        raise ValueError(ended.stderr)
    graph, found = json.loads(ended.stdout), {}
    labels = {target["id"]: target["label"] for target in graph["targets"]}
    for action in graph["actions"]:
        given = {it["key"]: it.get("value", "") for it in action["environmentVariables"]}
        asked = tuple(given.pop(name, None) for name in ASKING)
        needs = {it["key"] for it in action["executionInfo"]}
        [memory] = [it for it in needs if it.startswith("resources:memory:")]
        # The words for checked.sh have the variables that are in a step's key.
        rest = (action["mnemonic"], action["arguments"], action.get("paramFiles"), given, sorted(needs - {memory}))
        found[json.dumps(rest, sort_keys=True)] = asked, int(memory.rpartition(":")[2]), labels[action["targetId"]]
    return found


def check_both_ways():
    """A step that asks both ways gets two variables and reserves more memory. All else stays as it is, and so does its key."""
    asking, once = ("--define=both_ways=1", "--define=questions=/questions"), {LARGE, LOGIC[0]}
    usual = proof_steps()
    if kinds := {"Contracts", "Theorem", "Typing", "Verdict", "Logic"} - {json.loads(it)[0].removeprefix("Rattle") for it in usual}:
        sys.exit(f"error: Bazel names no step of these kinds: {kinds}")
    if any(asked != (None, None) for asked, _, _ in usual.values()):
        sys.exit("error: a step asks both ways, though nobody asked for it")
    for options, left_out in ((asking, set()), ((*asking, f"--define=asked_once={','.join(sorted(once))}"), once)):
        steps = proof_steps(*options)
        if steps.keys() != usual.keys():
            sys.exit(f"error: {options} change more of a step than its variables: {min(steps.keys() ^ usual.keys())}")
        for step, (asked, memory, label) in steps.items():
            expected = (None, None) if label in left_out else ("1", "/questions")
            if asked != expected or (memory > usual[step][1]) != (label not in left_out):
                sys.exit(f"error: with {options} a step of {label} has {asked}, not {expected}, and reserves {memory} MB")
        print(f"with {' '.join(options)} {len(steps)} steps keep their keys, and all but those of {sorted(left_out)} ask both ways")
    for options in (("--define=both_ways=2", asking[1]), asking[:1], asking[1:]):
        try:
            proof_steps(*options)
        except ValueError as why:
            if "--define both_ways" in str(why):
                continue
            raise
        sys.exit(f"error: Bazel accepts {options}")


RULE = """
load("//bazel:checked.bzl", "CHECKED_ATTRIBUTES", "actions_for")

def _step_impl(ctx):
    output = ctx.actions.declare_file(ctx.label.name + ".theorem")
    actions_for(ctx, "theorem").run_shell(
        command = ctx.attr.command,
        tools = [ctx.file._tool],
        arguments = [output.path],
        inputs = depset(ctx.files.srcs),
        outputs = [output],
        progress_message = "Checking " + ctx.label.name,
        mnemonic = "RattleTheorem",
        execution_requirements = {},
    )
    return [DefaultInfo(files = depset([output]))]

step = rule(
    implementation = _step_impl,
    attrs = CHECKED_ATTRIBUTES | {
        "command": attr.string(),
        "large": attr.bool(),
        "srcs": attr.label_list(allow_files = True),
        "_tool": attr.label(default = "//bazel:checked.sh", allow_single_file = True),
    },
)
"""
# What each step does. The one that waits needs a proof that is refused, so it never begins.
ENDS = {"passes": "echo proof > $1", "refused": "false", "dies": "kill -9 $$", "stopped": "sleep 600", "waits": "echo proof > $1"}


def check_unended(*options):
    """Of a step that failed Bazel leaves at most an empty folder for its record, and it says nothing of one that was stopped with
    it. Only the mark tells."""
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder).resolve()
        (top / "bazel").mkdir()
        for name in ("bazel/checked.bzl", "bazel/checked.sh", ".bazelversion"):
            shutil.copy(RATTLE / name, top / name)
        (top / "MODULE.bazel").touch()
        inputs = ("checked", "compiler_theorems", "run_steps")
        (top / "BUILD.bazel").write_text(
            "".join(f'filegroup(name = "{name}", visibility = ["//visibility:public"])\n' for name in inputs)
        )
        (top / "bazel/BUILD.bazel").write_text('exports_files(["checked.sh"])\n')
        (top / "bazel/step.bzl").write_text(RULE)
        for kind in ("compiler", "library"):
            for name, command in ENDS.items():
                needs = f"//{kind}/refused" if name == "waits" else "source"
                rule = f'step(name = "{name}", srcs = ["{needs}"], command = "{command}", visibility = ["//visibility:public"])'
                (top / kind / name).mkdir(parents=True)
                (top / kind / name / "source").write_text(name)
                (top / kind / name / "BUILD.bazel").write_text(f'load("//bazel:step.bzl", "step")\n\n{rule}\n')
        bazel = [pinned.path("bazelisk"), "build", "--noshow_progress", "--keep_going", "--lockfile_mode=off", *options]
        try:
            for mode, kind in (("run", "compiler"), ("targets", "compiler"), ("compiler", "compiler"), ("record", "library")):
                shutil.rmtree(top / kept_proofs.BEGUN, ignore_errors=True)
                command = [*bazel, f"--define=checked={mode}", *kept_proofs.marking(top)]
                subprocess.run([*command, *(f"//{kind}/{name}" for name in ENDS if name != "stopped")], cwd=top)
                left = [step for step, _ in kept_proofs.unended(top)]
                if left != [f"{kind}/{name}/{name}.theorem" for name in ("dies", "refused")]:
                    sys.exit(f"error: with checked={mode} these steps began and didn't end: {left}")
                # As `timeout` stops the build of a job.
                running = subprocess.Popen([*command, f"//{kind}/stopped"], cwd=top, start_new_session=True)
                try:
                    until = time.monotonic() + 120
                    while len(kept_proofs.unended(top)) == len(left) and running.poll() is None and time.monotonic() < until:
                        time.sleep(0.5)
                finally:
                    os.killpg(running.pid, signal.SIGTERM)
                    running.wait(timeout=60)
                more = [step for step, _ in kept_proofs.unended(top) if step not in left]
                if more != [f"{kind}/stopped/stopped.theorem"]:
                    sys.exit(f"error: with checked={mode} a step that was stopped with Bazel left {more}")
                folders = {step: [*top.glob(f"bazel-out/*/bin/{step}.*record")] for step in left + more}
                if ended := [step for step, its in folders.items() if not all(map(kept_proofs.unfinished, its))]:
                    sys.exit(f"error: with checked={mode} these steps didn't end but have an entry: {ended}")
                print(f"with checked={mode} a step that was refused, died or was stopped leaves its mark, and no other")
                print(f"  and for its record {', '.join(f'{len(its)} empty for {step}' for step, its in folders.items())}")
        finally:
            subprocess.run([bazel[0], "clean", "--expunge"], cwd=top)


def check(mode):
    steps, expected = reading(mode, "bazel/checked[.]sh$"), []
    if mode == "take":
        expected = [(label, "RattleTake") for label in (CORE, CORE, CORE, CORE + ".tests", *LOGIC)]
    elif mode in ("record", "keep", "share", "compiler+share"):
        expected = [(CORE, "Rattle" + kind) for kind in ("Contracts", "Theorem", "Typing")]
        expected.append((CORE + ".tests", "RattleTheorem"))
        expected.extend((label, "RattleLogic") for label in LOGIC)
    if mode == "keep":
        expected.append((LARGE, "RattleTheorem"))
    if mode in ("compiler", "compiler+share"):
        # The test and verdict targets may keep a theorem. The verdict itself still has to run.
        for label in (LARGE, LARGE + ".tests", LARGE + "_verdict", "//compiler/base/memo:memo"):
            expected.append((label, "RattleTheorem"))
    if mode in ("targets", "run"):
        # Even a rule whose name ends in _verdict may have contracts and a theorem. Its verdict must run.
        libraries = [CORE, LARGE, "//compiler/base/memo:memo"]
        programs = [LARGE + "_verdict", "//tests/library/whole:whole"]
        for label in libraries + programs:
            expected.extend((label, "Rattle" + kind) for kind in ("Contracts", "Theorem"))
        expected.extend((label, "RattleTyping") for label in libraries)
        expected.extend((label + ".tests", "RattleTheorem") for label in (CORE, LARGE))
    if sorted(steps) != sorted(expected):
        sys.exit(f"error: checked={mode} expected {expected} to use checked.sh, got {steps}")
    print(f"checked={mode} uses checked.sh for {steps}")


if __name__ == "__main__":
    missing = subprocess.run(
        ["/bin/bash", "bazel/checked.sh", "--compress"], cwd=RATTLE, env={"PATH": ""}, text=True, capture_output=True
    )
    if not missing.returncode or "--compress requires zstd" not in missing.stderr:
        sys.exit("error: a compressed proof step must report a missing zstd")
    for choice in ("off", "keep", "record", "take", "share", "targets", "compiler", "compiler+share", "run"):
        check(choice)
    check_shared()
    check_arrival()
    check_both_ways()
    if sys.platform == "linux":  # a Mac lacks the tools of checked.sh
        check_unended()
