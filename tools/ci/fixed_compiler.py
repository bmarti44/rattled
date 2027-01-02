#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial in which main's compiler checks the proofs of an edited one: ./dev test --checked-by=main TARGET...

    fixed_compiler.py get              before Bazel: puts main's published compiler into rattle/build/rattle
    fixed_compiler.py report COMMIT    after Bazel: writes to checked-by.txt which theorems that compiler checked

An edited compiler makes every kept proof worthless, the library's too, and it is a slow build. Main's is a fast one and
serves many trials. It is that of the last commit of main below this branch that has a published one.

That is a quick answer for an author, and no evidence. It says that main's compiler accepts the edited crates and their
proofs, and nothing of what the edited compiler does. So tests.py leaves out each target that would only try main's.
"""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import earlier

ROOT = Path(__file__).resolve().parents[2]
RATTLE = ROOT / "rattle"
REPORT = "checked-by.txt"
LEFT_OUT = "left-out.txt"  # which targets tests.py didn't run
NAMED = "named-checks.json"  # the kind of each named build or test, before Bazel runs
MOST = 20  # commits of main to look at
# The kinds of rule that check a proof or run a crate's own code. A whole program also has the runtime of the compiler that
# made it, and its verdict is about that compiler's code.
# `logic` just gathers sources. Only `checked_logic` asks the compiler to check them.
KINDS = {"_library", "_theorem_test", "_crate_test", "_checked_test", "checked_logic"}
STEPS = ("contracts", "theorem", "typing")  # of a crate, each of which is taken or made by itself
# What main's compiler doesn't have of an edit, which may also be why it refuses something.
LACKS = {
    "the proof checker": ("antt/crates/", "antt/kernels/", "rattle/compiler/antt-facade/"),
    "how proofs are made": ("rattle/compiler/proving/",),
    "the logic embedded in the compiler": ("antt/lib/", "antt/port/", "rattle/logic/", "x86-model/"),
    "how the rules call it": ("rattle/bazel/",),
}


def said_by(*command, at=None):
    return subprocess.run(command, cwd=at or ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout


def get():
    # The report goes by what Bazel's folder holds, and another compiler may have checked what was there before.
    if any(Path.home().glob(".cache/bazel/_bazel_*")):
        raise SystemExit("error: Bazel has built something on this machine before, so take a new one")
    release = ("gh", "release", "view", "toolchain", "--repo", os.environ["GITHUB_REPOSITORY"], "--json", "assets")
    published = said_by(*release, "--jq", ".assets[].name").split()
    below = said_by("git", "merge-base", "origin/main", "HEAD").strip()
    with tempfile.TemporaryDirectory() as folder:
        main = Path(folder, "main")
        said_by("git", "worktree", "add", "--quiet", "--detach", main, below)
        try:
            for commit in said_by("git", "rev-list", "--first-parent", f"--max-count={MOST}", below).split():
                said_by("git", "checkout", "--quiet", "--detach", commit, at=main)
                if f"rattle-{said_by(main / 'tools/ci/compiler-inputs', at=main).strip()}.sha256" in published:
                    break
            else:
                raise SystemExit(f"error: none of the last {MOST} commits of main below this one has a published compiler")
            subprocess.run([main / "tools/ci/get-compiler", main], check=True)
            (RATTLE / "build").mkdir(parents=True, exist_ok=True)
            shutil.copy(main / "rattle/build/rattle", RATTLE / "build/rattle")
        finally:
            # A cleanup failure mustn't hide which compiler couldn't be built or downloaded.
            subprocess.run(["git", "worktree", "remove", "--force", main], cwd=ROOT, check=sys.exc_info()[0] is None)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"checked_by={commit}\n")


def checked(built):
    """The label of each crate whose theorem and types are checked. Bazel deletes what a failed step wrote.

    The step for types reads the theorem, so there is no file of it without one. A test's folder of runfiles has links to
    such files even if their step failed, so only plain files count, and nothing in those folders. The compiler
    writes an empty file when it finds no test code. That file says nothing was proved.
    A crate with its tests has only a theorem step. Keep the origin of each step separate. For example, an edit to a proof
    can leave its contracts intact.
    """
    files = [file for end in ("typing", "tests.theorem") for file in built.rglob(f"*.{end}")]
    found = {}
    for file in files:
        place = file.relative_to(built)
        if file.is_symlink() or not file.is_file() or place.parts[0] == "external" or not file.stat().st_size:
            continue
        if not any(part.endswith(".runfiles") for part in place.parts):
            steps = ("theorem",) if file.suffix == ".theorem" else STEPS
            taken = tuple(step for step in steps if any(file.parent.glob(f"{place.stem}.{step}.record/*.taken")))
            folder = "" if place.parent == Path(".") else place.parent
            found[f"//{folder}:{place.stem}"] = (steps, taken)
    return dict(sorted(found.items()))


def left_out_of(label):
    """The modules that a crate's theorem leaves out, as its BUILD.bazel says, which reads as Python does."""
    folder, _, name = label[2:].partition(":")
    build = RATTLE / folder / "BUILD.bazel"
    fallback = []
    for call in ast.walk(ast.parse(build.read_text(encoding="utf-8"))):
        if isinstance(call, ast.Call):
            words = {word.arg: word.value for word in call.keywords}
            keys = ("unproved", "unproved_tests") if name.endswith(".tests") else ("unproved",)
            try:
                if ast.literal_eval(words["name"]) == name.removesuffix(".tests"):
                    return [module for key in keys if key in words for module in ast.literal_eval(words[key])]
            except (KeyError, TypeError, ValueError):
                if any(key in words for key in keys):
                    fallback = ["module list unknown"]
    return fallback


def changed_since(commit):
    """The files that differ, with their plain names. One that moved is there under both."""
    return said_by("git", "diff", "-z", "--no-renames", "--name-only", commit, "HEAD").split("\0")[:-1]


def package(file):
    """The folder of rattle/ whose BUILD.bazel a file belongs to."""
    folders = Path(file).relative_to("rattle").parents
    return next((str(folder) for folder in folders if (RATTLE / folder / "BUILD.bazel").is_file()), ".")


def other_results(built, found, named, results):
    """Bazel's BUILT alone says nothing about proofs. Even a proved library may be built with --output_groups=code."""
    groups = {}
    for label, kind in sorted(named.items()):
        status = results.get(label, {}).get("status")
        if status == "PASSED":
            what = "Standalone AnTT tests passed" if kind == "_checked_test" else "Tests passed"
        elif status == "BUILT" and label not in found:
            folder, _, name = label[2:].partition(":")
            output = built / folder / f"{name}.logic"
            if kind == "checked_logic" and output.is_dir() and not output.is_symlink():
                reused = any(output.parent.glob(f"{output.name}.record/*.taken"))
                what = "Logic reused" if reused else "Logic checked in this run"
            elif kind == "_library" and antt_output(output.parent / f"{name}.checked"):
                what = "Libraries checked by standalone AnTT"
            else:
                what = "Built with no completed theorem reported for this target"
        else:
            continue
        groups.setdefault(what, []).append(label)
    return [f"  {what} — {' '.join(labels)}" for what, labels in groups.items()]


def antt_output(folder):
    return not folder.is_symlink() and folder.is_dir() and any(folder.glob("*.oantt"))


def report(commit, built, changed, left_out, failed, named=None, results=None):
    compiler = hashlib.sha256((RATTLE / "build/rattle").read_bytes()).hexdigest()
    found = checked(built)
    here = [label for label, (_, taken) in found.items() if not taken]
    earlier = [label for label, (steps, taken) in found.items() if steps == taken]
    lines = [
        f"  Main's compiler is of commit {commit}, SHA-256 {compiler}",
        f"  {len(found)} completed crate theorems. All steps in this run — {' '.join(here) or 'none'}",
        f"  All steps reused from the same inputs — {' '.join(earlier) or 'none'}",
    ]
    if not found:
        lines.append("  NO CRATE THEOREM was checked or reused. A successful build alone shows no proof.")
    for label, (steps, taken) in found.items():
        if taken and steps != taken:
            made = [step for step in steps if step not in taken]
            lines.append(f"  {label} used earlier {', '.join(taken)} and checked {', '.join(made)} in this run")
    lines.extend(other_results(built, found, named or {}, results or {}))
    if parts := [f"{label} ({' '.join(modules)})" for label in found if (modules := left_out_of(label))]:
        lines.append(f"  NOT WHOLE, since these theorems leave out modules of their crates: {', '.join(parts)}")
    # Rattle also accepts crates written in Rust syntax. The bootstrap and the facade have Rust's own sources.
    folders = {
        package(file)
        for file in changed
        if file.startswith("rattle/")
        and (
            file.endswith((".rt", ".antt"))
            or (file.endswith(".rs") and not file.startswith(("rattle/bootstrap/", "rattle/compiler/antt-facade/")))
        )
    }
    folders -= {label[2:].partition(":")[0] for label in found}
    # A library in AnTT alone has a folder of what was checked instead.
    if missing := sorted(folder for folder in folders if not any(map(antt_output, (built / folder).glob("*.checked")))):
        lines.append(f"  CHANGED SINCE THAT COMMIT, AND NO THEOREM CHECKED THERE: {' '.join(missing)}")
    if left_out:
        lines.append(f"  NOT RUN in this trial — {' '.join(left_out)}")
    for what, places in LACKS.items():
        if any(file.startswith(places) and "/tests/" not in file for file in changed):
            lines.append(f"  IT LACKS YOUR CHANGE to {what}")
    own = [file for file in changed if file.startswith("rattle/compiler/") and file.endswith(".rt") and "/tests/" not in file]
    if own:
        crates = " ".join(sorted({package(file) for file in own}))
        lines.append(f"  IT LACKS YOUR EDIT of {crates}, so nothing here was compiled or proved with that")
    if failed and any("IT LACKS" in line for line in lines):
        lines.append("  WHAT FAILED MAY BE NO MISTAKE OF YOURS. If a proof needs what only the edited compiler does, main's can't")
        lines.append("  accept it. Try without --checked-by=main")
    last = "THIS TRIAL SELECTED MAIN'S COMPILER"
    return [*lines, f"  {last}. That says nothing of what yours does, and is no evidence for a merge"]


def results_here():
    from tests import results_in  # which imports this file

    return [results_in(file) for file in Path().glob("results-*.json")]


if __name__ == "__main__":
    if sys.argv[1:] == ["get"]:
        get()
    elif len(sys.argv) == 3 and sys.argv[1] == "report":
        changed = changed_since(sys.argv[2])
        left_out = Path(LEFT_OUT).read_text(encoding="utf-8").split() if Path(LEFT_OUT).exists() else []
        results = results_here()
        failed = (
            not results
            or not all(results)
            or any(it["status"] not in ("PASSED", "BUILT") for found in results for it in found.values())
        )
        named = json.loads(Path(NAMED).read_text(encoding="utf-8")) if Path(NAMED).exists() else {}
        statuses = {label: result for found in results for label, result in found.items()}
        lines = report(sys.argv[2], (RATTLE / "bazel-bin").resolve(), changed, left_out, failed, named, statuses)
        Path(REPORT).write_text("\n".join(lines) + "\n", encoding="utf-8")
        earlier.tell(*lines)
    else:
        sys.exit(__doc__)
