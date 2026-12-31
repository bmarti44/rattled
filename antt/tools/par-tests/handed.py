#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Hands the test programs that one machine built to others, which then test without building.

    handed.py pack ROOT FILE           packs what par_tests.py built in ROOT, devloop.sh's directory, and all that the tests start.
                                       Of the test programs only those whose paths it reads, one a line (par_tests.py needs)
    handed.py take ROOT FILE SHA256    unpacks it in ROOT

A machine that takes FILE runs these programs in place of its own build. So it fails, and tests nothing, unless FILE has the
SHA-256 that the builder told, and its programs are of the commit that is checked out here, with nothing changed. FILE has the
list of all test programs, but only those of one share, and that run fails if one of its own isn't there. They hold
absolute paths too, so ROOT and the checkout have to lie where the builder had them. Nor may ROOT hold programs already.

Exit status: 0, done. 2, there is nothing to test with, and the last line says why.
"""

import contextlib
import hashlib
import json
import os
import pathlib
import subprocess
import sys

TREE = pathlib.Path(__file__).resolve().parents[2]  # antt's folder
LIST, ABOUT = "test-programs.json", "handed.json"  # in ROOT: what par_tests.py is to run, and whose programs these are
BUILT = ("build", "target")  # where cargo builds, below ROOT


def stop(words):
    print("handed.py: " + words, file=sys.stderr)
    sys.exit(2)


def git(tree, *words):
    done = subprocess.run(["git", *words], cwd=tree, stdout=subprocess.PIPE, text=True)
    if done.returncode:
        stop(f"'git {' '.join(words)}' failed, so nothing says which commit this is")
    return done.stdout.strip()


def about(root, tree):
    """Whose programs these are. A tree that differs from its commit is no commit's."""
    if changed := git(tree, "status", "--porcelain", "--", "."):
        stop(f"these files aren't as in the commit:\n{changed}")
    return {"commit": git(tree, "rev-parse", "HEAD"), "tree": str(tree), "root": str(root)}


def listed(root):
    """The paths of all test programs that were built."""
    return {pathlib.Path(p["program"]) for p in json.loads((root / LIST).read_text())}


def programs_of(root, needed):
    """The same of the needed ones, each of which has to be there."""
    programs = sorted({pathlib.Path(p) for p in needed})
    if not programs:
        stop("nobody said which programs are needed")
    if others := sorted(set(programs) - listed(root)):
        stop(f"{root / LIST} doesn't name {others[0]}")
    for program in programs:
        if not program.is_relative_to(root) or not os.access(program, os.X_OK) or not program.is_file():
            stop(f"{program} is no program in {root}")
    return programs


def sha256(file):
    with open(file, "rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def pipe(first, second, words=""):
    """Runs two commands, the second on what the first writes. Either can fail."""
    one = subprocess.Popen(first, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    two = subprocess.Popen(second, stdin=one.stdout)
    one.stdout.close()  # or the first wouldn't hear that the second ended
    with contextlib.suppress(BrokenPipeError):  # it ended early, and its status says so
        one.stdin.write(words.encode())
        one.stdin.close()
    two.wait()
    one.wait()
    if one.returncode or two.returncode:
        stop(f"{first[0]} ended with status {one.returncode}, and {second[0]} with {two.returncode}")


def pack(root, file, needed, tree=TREE):
    programs = programs_of(root, needed)
    (root / ABOUT).write_text(json.dumps(about(root, tree) | {"programs": [str(p) for p in programs]}))
    # Tests also start antt's own programs, and write below cargo's `tmp`. Cargo names all of them by absolute paths.
    found = [p for top in BUILT for p in (root / top).rglob("*") if p.is_file() and not p.is_symlink() and os.access(p, os.X_OK)]
    found = {p for p in found if not p.name.startswith(("build-script-", "build_script_"))} - listed(root) | {*programs}
    found |= {root / top / "tmp" for top in BUILT if (root / top / "tmp").is_dir()}
    names = [LIST, ABOUT, *sorted(str(p.relative_to(root)) for p in found)]
    # The programs are much alike, so zstd looks back far. A file that is half written has another name.
    half = file.with_name(file.name + ".half")
    pipe(
        ["tar", "-C", str(root), "-cf", "-", "-T", "-"],
        ["zstd", "-T0", "--long=27", "-q", "-f", "-o", str(half)],
        "\n".join(names) + "\n",
    )
    half.rename(file)
    others, size = len(names) - len(programs) - 2, file.stat().st_size / 1e9
    print(f"   {len(programs)} test programs and {others} other files packed: {size:.2f} GB")


def take(root, file, told, tree=TREE):
    here = about(root, tree)
    if there := [name for name in (LIST, *BUILT) if (root / name).exists()]:
        stop(f"{root} already has {', '.join(there)}. Remove that, or the tests could run other programs than those handed over")
    if not file.is_file():
        stop(f"there is no file {file}: no programs were handed over")
    if (found := sha256(file)) != told:
        stop(f"{file} has the SHA-256 {found}, and the builder told '{told}'")
    root.mkdir(parents=True, exist_ok=True)
    pipe(["zstd", "-dcq", "--long=27", str(file)], ["tar", "-C", str(root), "-xf", "-"])
    whose = json.loads((root / ABOUT).read_text())
    needed = whose.pop("programs", [])
    if whose != here:
        stop(f"these programs are of {whose}, and this is {here}")
    print(f"   {len(programs_of(root, needed))} test programs of {here['commit']} taken, SHA-256 {told}")


def main(argv):
    if len(argv) not in (3, 4) or argv[0] != ("pack" if len(argv) == 3 else "take"):
        stop("usage: handed.py pack ROOT FILE, or handed.py take ROOT FILE SHA256")
    root, file = (pathlib.Path(os.path.abspath(it)) for it in argv[1:3])
    pack(root, file, sys.stdin.read().splitlines()) if argv[0] == "pack" else take(root, file, argv[3])


if __name__ == "__main__":
    main(sys.argv[1:])
