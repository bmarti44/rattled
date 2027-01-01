#!/usr/bin/env python3
"""Ask Bazel which actions can take or record proofs, and which ask AnTT both ways, without building a compiler or running a proof.

On Linux it also runs made-up steps through the same rule, to see what is left of each, also of one that doesn't come to an end.
"""

import base64
import hashlib
import itertools
import json
import os
import re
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
import receipts  # noqa: E402

LARGE = "//compiler/resolve:resolve"
CORE = "//library/core:core"
LOGIC = ("//bazel:checked_logic", "//bazel:checked_linux_logic")
BIN = "bazel-out/k8-fastbuild/bin"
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


def check_unread():
    """A lookup that was interrupted may leave anything in build/checked. An ARM64 job then runs with `run`, and no step of it may
    read that. With `targets` they do, so the question finds such steps."""
    entry = RATTLE / "build/checked" / f"{'0' * 64}.tar"
    if entry.parent.exists():
        sys.exit("error: this needs a checkout without rattle/build/checked")
    entry.parent.mkdir(parents=True)
    try:
        entry.write_bytes(b"")
        steps = {mode: reading(mode, "build/checked/.*") for mode in ("targets", "run")}
    finally:
        shutil.rmtree(entry.parent)
    if steps["run"] or not steps["targets"]:
        sys.exit(f"error: only checked=targets may read build/checked, but these do: {steps}")
    print("with checked=run no step reads what is in build/checked")


def check_shared():
    """The test parts name the crates whose steps they hand each other. A name that is no crate changes nothing."""
    for named, crates in (((LARGE, CORE), (LARGE, CORE)), ((CORE + "s", "//library/cores:core"), ()), ((), ())):
        steps = reading("run", "bazel/checked[.]sh$", f"--define=shared={','.join(named)}")
        expected = [(label, "Rattle" + kind) for label in crates for kind in ("Contracts", "Theorem", "Typing")]
        if sorted(steps) != sorted(expected):
            sys.exit(f"error: with shared={named} expected {expected} to use checked.sh, got {steps}")
        print(f"checked=run with shared={named} uses checked.sh for {steps}")


def check_receipts():
    """In a job that compares, each proof step goes through checked.sh, with a key or without. A verdict does only if it has one."""
    libraries = [CORE, LARGE, "//compiler/base/memo:memo"]
    programs = [LARGE + "_verdict", "//tests/library/whole:whole"]
    expected = {(label, "Rattle" + kind) for label in libraries + programs for kind in ("Contracts", "Theorem")}
    expected |= {(label, "RattleTyping") for label in libraries} | {(label, "RattleLogic") for label in LOGIC}
    expected |= {(label + ".tests", "RattleTheorem") for label in (CORE, LARGE)}
    for mode in kept_proofs.COMPARED:
        steps = {*reading(mode, "bazel/checked[.]sh$", "--define=begun=/begun")}
        if not expected <= steps or (others := {kind for _, kind in steps} - {kind for _, kind in expected}):
            sys.exit(f"error: with checked={mode} these leave no receipt: {sorted(expected - steps)}, or these do: {others}")
        print(f"checked={mode} has {len(steps)} steps that leave receipts")
    if reading("take", "bazel/checked[.]sh$", "--define=begun=/begun") != reading("take", "bazel/checked[.]sh$"):
        sys.exit("error: with checked=take, which compares nothing, a folder for receipts changes which steps use checked.sh")


def check_logic():
    """The folder of each checked logic has the ending by which receipts.py knows it, and its step leaves a receipt."""
    asked = [pinned.path("bazelisk"), "query", "--noshow_progress", 'kind("checked_logic rule", //bazel:all + //compiler:all)']
    rules = subprocess.check_output(asked, cwd=RATTLE, text=True).split()
    expected = sorted(f"{it.removeprefix('//').replace(':', '/')}.logic" for it in rules)
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=text", "--include_commandline=false"]
    command += ["--define=checked=note", "--define=begun=/begun"]
    own = " + ".join(rules)
    for which in (own, f'inputs("bazel/checked[.]sh$", {own})'):
        text = subprocess.check_output([*command, f'mnemonic("RattleLogic", {which})'], cwd=RATTLE, text=True)
        folders = sorted(it.partition("/bin/")[2] for it in re.findall(r"^  Outputs: \[([^], ]+)", text, re.MULTILINE))
        if folders != expected or not {*LOGIC, "//compiler:front_logic"} <= {*rules}:
            sys.exit(f"error: each of {expected} has to be in a folder of this name and to leave a receipt, not {folders}")
    if not all(map(receipts.LOGIC.fullmatch, expected)):
        sys.exit(f"error: receipts.py doesn't know each of {expected}")
    print(f"each checked logic is in a folder that receipts.py knows, and leaves a receipt: {expected}")


def check_module_files():
    """Of two parts of a run that prove the same crate, one leaves out the files of the modules that AnTT checked (`unfiled` in
    shares.py). Only a theorem step that the parts hand each other can do so. In every other build each step leaves all files."""
    always = [LARGE + ".tests", LARGE + "_verdict", CORE, CORE + ".tests", "//tests/library/whole:whole"]
    asked, shared = f"--define=unfiled={LARGE}", f"--define=shared={CORE},{LARGE}"
    command = [pinned.path("bazelisk"), "aquery", "--noshow_progress", "--output=jsonproto", "--include_param_files"]
    steps = f'mnemonic("Rattle(Contracts|Typing|Theorem)", set({" ".join([LARGE, *always])}))'
    for options in (
        ["--define=checked=run", shared, asked],
        ["--define=checked=run", f"--define=shared={CORE}", asked],
        *([f"--define=checked={mode}", shared, asked] for mode in ("off", *kept_proofs.COMPARED) if mode != "run"),
        [asked],
    ):
        graph = json.loads(subprocess.check_output([*command, *options, steps], cwd=RATTLE))
        labels = {target["id"]: target["label"] for target in graph["targets"]}
        found = []
        for action in graph["actions"]:
            words = [*action["arguments"], *(word for it in action.get("paramFiles", []) for word in it.get("arguments", []))]
            if any("no-module-files" in word for word in words):
                sys.exit(f"error: with {options} {labels[action['targetId']]} leaves no module files, and no receipt says so")
            if "--unfiled" in words:
                found.append((labels[action["targetId"]], action["mnemonic"]))
        expected = [(LARGE, "RattleTheorem")] if options[:2] == ["--define=checked=run", shared] else []
        if len(graph["actions"]) < 10 or found != expected:
            sys.exit(f"error: with {options} {found} of {len(graph['actions'])} steps leave no module files, not {expected}")
    script = subprocess.check_output(
        [*command[:3], "--output=text", "--include_file_write_contents", *options, f'mnemonic("FileWrite", {LARGE}.dev)'],
        cwd=RATTLE,
        text=True,
    )
    script = "\n".join(re.findall(r"^  FileWriteContents: \[(.*)\]$", script, re.MULTILINE))
    script = base64.b64decode(script).decode() if re.fullmatch(r"[A-Za-z0-9+/=]+", script) else script
    if "--trial" not in script or "no-module-files" in script:
        sys.exit(f"error: the script {LARGE}.dev goes on from its module files, so it has to keep them: {script[:2000]}")
    print(f"only the theorem step of a shared crate that is named leaves no module files, {LARGE} here")


def check_unfiled():
    """What checked.sh says of the files that a step left, and that they change nothing of its key and its archive."""
    leaves = {
        "files": 'touch "$1.cache/A.oantt"',
        "files with long names": 'mkdir "$1.cache/long" && touch "$1.cache/long/A.oantt"',
        "files that nobody reads": 'mkdir "$1.cache/records" && touch "$1.cache/records/A.oantt"',
        "nothing": ":",
        "as it is told": 'touch "$1.cache/$(if [ "$2" = --no-module-files ]; then echo no-module-files; else echo A.oantt; fi)"',
        "both": 'touch "$1.cache/A.oantt" "$1.cache/no-module-files"',
    }
    expected = {
        ("files", False): "filed",
        ("files with long names", False): "filed",
        ("files that nobody reads", False): "",
        ("nothing", False): "",
        ("as it is told", False): "filed",
        ("as it is told", True): "unfiled",
    }  # all others are refused
    found = {}
    for (why, command), is_told in itertools.product(leaves.items(), (False, True)):
        with tempfile.TemporaryDirectory() as folder:
            top, step = Path(folder), "compiler/a/a.theorem"
            output = top / BIN / step
            (output.parent / "a.theorem.cache").mkdir(parents=True)
            (top / kept_proofs.BEGUN).mkdir(parents=True)
            (top / "compiler").touch()
            (top / "inputs").write_text("compiler\n")
            (top / "outputs").write_text(f"{BIN}/{step}\n")
            words = ["--begun", str(top / kept_proofs.BEGUN), *(["--unfiled"] if is_told else []), BIN, "", "compiler", "inputs"]
            words += ["outputs", "{}", f'{command} && echo proof > "$1"', "", f"{BIN}/{step}.record", f"{BIN}/{step}"]
            ran = subprocess.run(["bash", RATTLE / "bazel/checked.sh", *words], cwd=top, text=True, capture_output=True)
            steps, errors = receipts.read(top)
            [it] = steps
            if (ran.returncode != 0) != (it.what == "began") or errors:
                sys.exit(f"error: a step that leaves {why} ended with {ran.returncode}, and says {it}. {errors} {ran.stderr}")
            if it.what == "made":
                found[why, is_told] = it
            elif "module files" not in ran.stderr:
                sys.exit(f"error: a step that leaves {why} was refused for another reason: {ran.stderr}")
    if (said := {case: it.modules for case, it in found.items()}) != expected:
        sys.exit(f"error: of the files that they left these steps say {said}, not {expected}")
    with_files, without = found["as it is told", False], found["as it is told", True]
    if (with_files.key, with_files.archive, with_files.outputs) != (without.key, without.archive, without.outputs):
        sys.exit(f"error: a step that leaves out its module files has another key or archive: {with_files} {without}")
    print(f"a step says whether it left module files, under the same key: {list(expected.items())}")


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


def sha256(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def unended(top):
    return [it for it in receipts.read(top)[0] if it.what == "began"]


def check_fits(top, when, without=None):
    """Nothing is wrong with the receipts and Bazel's folder, but that these steps didn't end."""
    steps, errors = receipts.read(top)
    steps = [it for it in steps if it != without]
    errors += receipts.faults(top, steps)
    if errors != [receipts.said(it) for it in steps if it.what == "began"]:
        sys.exit(f"error: {when} the receipts and Bazel's folder don't fit: {errors}")


def check_made(top, mode, kind, has_key):
    """What the receipts say of the step that passes."""
    step = f"{kind}/passes/passes.theorem"
    found, errors = receipts.read(top)
    [made] = [it for it in found if it.step == step]  # which also began, with all else the same, or `read` would say so
    [file] = [it for it in top.glob(f"bazel-out/*/bin/{step}")]
    [*records] = [it for folder in file.parent.glob(f"{file.name}.*record") for it in folder.iterdir()]
    archive = sha256(records[0]) if records else ""
    says = (made.what, made.configuration, made.key, made.archive, made.outputs)
    expected = ("made", str(file.relative_to(top)).removesuffix(f"/{step}"), records[0].stem if records else "", archive)
    if errors or (*expected, {step: sha256(file)}) != says:
        sys.exit(f"error: with checked={mode} the receipts say {made}, not {expected}. {errors}")
    if bool(made.key) != has_key or len(records) != has_key:
        sys.exit(f"error: with checked={mode} a step has the key {made.key!r}, and {len(records)} records")
    return step, made, records


def check_unended(*options):
    """Of a step that failed Bazel leaves at most an empty folder for its record, and it says nothing of one that was stopped with
    it. Only the receipt tells."""
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder).resolve()
        (top / "bazel").mkdir()
        for name in ("bazel/checked.bzl", "bazel/checked.sh", ".bazelversion"):
            shutil.copy(RATTLE / name, top / name)
        (top / "MODULE.bazel").touch()
        inputs = {"checked": "checked/*.tar", "compiler_theorems": "compiler-theorems/*.tar", "run_steps": "run-steps/**/*.tar"}
        (top / "BUILD.bazel").write_text(
            "".join(
                f'filegroup(name = "{name}", srcs = glob(["build/{files}"], allow_empty = True), '
                'visibility = ["//visibility:public"])\n'
                for name, files in inputs.items()
            )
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
            for mode, kind, has_key in (
                ("run", "compiler", True),
                ("targets", "compiler", True),
                ("compiler", "compiler", True),
                ("record", "library", True),
                ("record", "compiler", False),
                ("note", "library", False),
            ):
                shutil.rmtree(top / kept_proofs.BEGUN, ignore_errors=True)
                subprocess.run([bazel[0], "clean"], cwd=top, check=True)  # as on a machine of its own
                command = [*bazel, f"--define=checked={mode}", *kept_proofs.marking(top)]
                subprocess.run([*command, *(f"//{kind}/{name}" for name in ENDS if name != "stopped")], cwd=top)
                left = [it.step for it in unended(top)]
                if left != [f"{kind}/{name}/{name}.theorem" for name in ("dies", "refused")]:
                    sys.exit(f"error: with checked={mode} these steps began and didn't end: {left}")
                step, made, records = check_made(top, mode, kind, has_key)
                # As `timeout` stops the build of a job.
                running = subprocess.Popen([*command, f"//{kind}/stopped"], cwd=top, start_new_session=True)
                try:
                    until = time.monotonic() + 120
                    while len(unended(top)) == len(left) and running.poll() is None and time.monotonic() < until:
                        time.sleep(0.5)
                finally:
                    os.killpg(running.pid, signal.SIGTERM)
                    running.wait(timeout=60)
                more = [it.step for it in unended(top) if it.step not in left]
                if more != [f"{kind}/stopped/stopped.theorem"]:
                    sys.exit(f"error: with checked={mode} a step that was stopped with Bazel left {more}")
                check_fits(top, f"with checked={mode}")  # which says so too if one of these has an entry in its record
                folders = {step: [*top.glob(f"bazel-out/*/bin/{step}.*record")] for step in left + more}
                print(f"with checked={mode} a step that was refused, died or was stopped leaves only its first receipt")
                print(f"  and for its record {', '.join(f'{len(its)} empty for {step}' for step, its in folders.items())}")
                if mode == "run":
                    arrived = top / "build/run-steps" / step / records[0].name
                    arrived.parent.mkdir(parents=True)
                    shutil.copy(records[0], arrived)
                    subprocess.run([*command, f"//{kind}/passes"], cwd=top, check=True)
                    [*_, last] = [it for it in receipts.read(top)[0] if it.what == "taken"] or [None]
                    if not last or last != made._replace(id=last.id, what="taken", archive=sha256(arrived)):
                        sys.exit(f"error: the step took {arrived}, which {made} says what is in, but its receipt says {last}")
                    check_fits(top, "after a step was taken", without=made)
                    shutil.rmtree(top / "build/run-steps")
                    print("  and one that is taken leaves one with the SHA-256 of what arrived, and of each file that was in it")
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
    for choice in ("off", "note", "keep", "record", "take", "share", "targets", "compiler", "compiler+share", "run"):
        check(choice)
    check_shared()
    check_receipts()
    check_logic()
    check_module_files()
    check_arrival()
    check_unread()
    check_both_ways()
    if sys.platform == "linux":  # a Mac lacks the tools of checked.sh
        check_unfiled()
        check_unended()
