#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Has the small compiler for ARM64 compile itself there, and compares every file with what x86-64 wrote.

    rebuild.py write COMPILER FOLDER    on x86-64, after Bazel has built COMPILER, which is that of BUILD.bazel
    rebuild.py check FOLDER             on ARM64, in a checkout of the same commit

The first compiles the compiler's own source with COMPILER, crate by crate. That gives the same compiler as a program
for ARM64. The second has that one do the same steps again. Each step says how many threads it may take, as in Bazel.
"""

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

from compile import BUILT, RATTLE, actions, after, file_of, run_all

ITSELF = "//targets/aarch64-linux/tests:compiler"
TARGET = "--define=target=aarch64-linux"


def steps():
    """The steps by the file that each writes, the compiler's own file, and the sources that Bazel wrote."""
    kinds = f'mnemonic("^(RattleInterface|RattleObject)$", deps({ITSELF}))'
    found = {}
    for action in actions(kinds, TARGET).values():
        words = action["arguments"][1:]
        if words[0] == "interface" or "--baseline" in words:
            found[after(words, "--output")[0]] = words
    written = {file for words in found.values() for file in after(words, "--output") + after(words, "--codegen-output")}
    named = {file: BUILT + file.split("/bin/", 1)[1] for file in written}
    jobs = {named[output]: [named.get(word, word) for word in words] for output, words in found.items()}
    roots = {word for words in found.values() for word in words if word.startswith("bazel-out/") and word not in written}

    own = BUILT + file_of(ITSELF) + ".rto"
    objects = {}

    def add_below(words):
        for interface in after(words, "--interface"):
            if interface not in objects:
                stem = interface.removesuffix(".rti")
                objects[interface] = next(it for it in (stem + ".baseline.rto", stem + ".rto") if it in jobs)
                add_below(jobs[interface])

    add_below(jobs[own])
    linked = own.removesuffix(".rto") + ".linked"
    names = jobs[own][1 : jobs[own].index("--threads")]
    jobs[linked] = ["link", *names, "--unproved", "--output", linked, *objects.values(), own]
    return jobs, linked, roots


def run(compiler, jobs, linked):
    """Does all steps, and gives a hash of each file."""
    shutil.rmtree(RATTLE / BUILT, ignore_errors=True)
    start = time.monotonic()
    failed = run_all(str(Path(compiler).resolve()), jobs, [linked])
    for job, why in failed.items():
        sys.exit(f"{job}: {why[:3000]}")
    files = sorted(path for path in (RATTLE / BUILT).rglob("*") if path.is_file())
    print(f"{len(files)} files in {time.monotonic() - start:.0f} seconds")
    return {str(path.relative_to(RATTLE)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def write(compiler, folder):
    out = Path(folder).resolve()
    out.mkdir(parents=True)
    jobs, linked, roots = steps()
    hashes = run(compiler, jobs, linked)
    shutil.copy(RATTLE / linked, out / "compiler")
    for root in roots:
        source = Path(root).parent
        shutil.copytree(RATTLE / source, out / "sources" / source, dirs_exist_ok=True)
    (out / "steps.json").write_text(json.dumps({"jobs": jobs, "linked": linked, "hashes": hashes}), encoding="utf-8")


def check(name):
    folder = Path(name).resolve()
    known = json.loads((folder / "steps.json").read_text(encoding="utf-8"))
    shutil.copytree(folder / "sources", RATTLE, dirs_exist_ok=True)
    compiler = folder / "compiler"
    compiler.chmod(0o755)
    hashes = run(compiler, known["jobs"], known["linked"])
    differ = [file for file in known["hashes"].keys() | hashes.keys() if known["hashes"].get(file) != hashes.get(file)]
    print(f"{len(hashes)} files, {len(differ)} differ", *sorted(differ), sep="\n  ")
    print("the compiler:", hashes.get(known["linked"]))
    sys.exit(bool(differ))


if __name__ == "__main__":
    {"write": write, "check": check}[sys.argv[1]](*sys.argv[2:])
