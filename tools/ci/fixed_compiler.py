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
MOST = 20  # commits of main to look at
# The kinds of rule that check a proof or run a crate's own code. A whole program also has the runtime of the compiler that
# made it, and its verdict is about that compiler's code.
KINDS = {"_library", "_theorem_test", "_crate_test", "_checked_test", "checked_logic", "logic"}
# What main's compiler doesn't have of an edit, which may also be why it refuses something.
LACKS = {
    "the proof checker": ("antt/crates/", "antt/kernels/", "rattle/compiler/antt-facade/"),
    "how proofs are made": ("rattle/compiler/proving/",),
    "the logic, of which it takes only its own texts": ("antt/lib/", "antt/port/", "rattle/logic/", "x86-model/"),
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
        for commit in said_by("git", "rev-list", "--first-parent", f"--max-count={MOST}", below).split():
            said_by("git", "checkout", "--quiet", "--detach", commit, at=main)
            if f"rattle-{said_by(main / 'tools/ci/compiler-inputs', at=main).strip()}.sha256" in published:
                break
        else:
            raise SystemExit(f"error: none of the last {MOST} commits of main below this one has a published compiler")
        subprocess.run([main / "tools/ci/get-compiler", main], check=True)
        (RATTLE / "build").mkdir(parents=True, exist_ok=True)
        shutil.copy(main / "rattle/build/rattle", RATTLE / "build/rattle")
        said_by("git", "worktree", "remove", "--force", main)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"checked_by={commit}\n")


def checked(built):
    """The label of each crate whose theorem and types are checked. Bazel deletes what a failed step wrote.

    The step for types reads the theorem, so there is no file of it without one. A test's folder of runfiles has links to
    such files even if their step failed, so only plain files count, and nothing in those folders.
    A crate with its tests has no step for types, since nothing else uses it. With each label comes whether it was taken from
    an earlier run, as checked.sh records beside it: the same compiler checked the same inputs there.
    """
    files = [file for end in ("typing", "tests.theorem") for file in built.rglob(f"*.{end}")]
    found = {}
    for file in files:
        place = file.relative_to(built)
        if file.is_symlink() or not file.is_file() or place.parts[0] == "external":
            continue
        if not any(part.endswith(".runfiles") for part in place.parts):
            found[f"//{place.parent}:{place.stem}"] = any(file.with_name(f"{file.name}.record").glob("*.taken"))
    return dict(sorted(found.items()))


def package(file):
    """The folder of rattle/ whose BUILD.bazel a file belongs to."""
    folders = Path(file).relative_to("rattle").parents
    return next((str(folder) for folder in folders if (RATTLE / folder / "BUILD.bazel").is_file()), ".")


def report(commit, built, changed, left_out, failed):
    compiler = hashlib.sha256((RATTLE / "build/rattle").read_bytes()).hexdigest()
    found = checked(built)
    lines = [
        f"  Main's compiler is of commit {commit}, SHA-256 {compiler}",
        f"  It checked {len(found)} theorems. In this run: {' '.join(it for it in found if not found[it]) or 'none'}",
        f"  In an earlier run, of the same inputs: {' '.join(it for it in found if found[it]) or 'none'}",
    ]
    folders = {package(file) for file in changed if file.startswith("rattle/") and file.endswith((".rt", ".antt"))}
    folders -= {label[2:].partition(":")[0] for label in found}
    # A library in AnTT alone has a folder of what was checked instead.
    if missing := sorted(folder for folder in folders if not any((built / folder).glob("*.checked"))):
        lines.append(f"  CHANGED SINCE THAT COMMIT, AND NO THEOREM CHECKED THERE: {' '.join(missing)}")
    if left_out:
        lines.append(f"  NOT RUN, since these would only try main's compiler: {' '.join(left_out)}")
    for what, places in LACKS.items():
        if any(file.startswith(places) and "/tests/" not in file for file in changed):
            lines.append(f"  IT LACKS YOUR CHANGE to {what}, so nothing here has tried that")
    own = [file for file in changed if file.startswith("rattle/compiler/") and file.endswith(".rt") and "/tests/" not in file]
    if failed and (own or any("LACKS" in line for line in lines)):
        crates = " ".join(sorted({package(file) for file in own})) or "none of its crates"
        lines.append(f"  WHAT FAILED MAY BE NO MISTAKE OF YOURS: main's compiler works as before your edit of {crates}.")
        lines.append("  If a proof needs what only the edited compiler does, main's can't accept it. Try without --checked-by=main")
    last = "MAIN'S COMPILER CHECKED THESE PROOFS AND BUILT THESE TESTS, NOT YOURS"
    return [*lines, f"  {last}. That says nothing of what yours does, and is no evidence for a merge"]


if __name__ == "__main__":
    if sys.argv[1:] == ["get"]:
        get()
    elif len(sys.argv) == 3 and sys.argv[1] == "report":
        changed = said_by("git", "diff", "--name-only", sys.argv[2], "HEAD").splitlines()
        left_out = Path(LEFT_OUT).read_text(encoding="utf-8").split() if Path(LEFT_OUT).exists() else []
        results = [json.loads(file.read_text(encoding="utf-8")) for file in Path().glob("results-*.json")]
        failed = not results or any(it["status"] not in ("PASSED", "BUILT") for found in results for it in found.values())
        lines = report(sys.argv[2], (RATTLE / "bazel-bin").resolve(), changed, left_out, failed)
        Path(REPORT).write_text("\n".join(lines) + "\n", encoding="utf-8")
        earlier.tell(*lines)
    else:
        sys.exit(__doc__)
