#!/usr/bin/env python3
"""TRIAL. The verdict (and the theorem step) of two compilers in turn, on one machine: seconds, and whether they write the same bytes.

    two.py OLD NEW ROUNDS    each a rattle/ folder with build/rattle; both use OLD's library
"""

import hashlib
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

OLD, NEW = (Path(it).resolve() for it in sys.argv[1:3])
ROUNDS = int(sys.argv[3])
WORK = Path("/tmp/two")
PROGRAMS = {
    "empty": "fn main() {}\n",
    "words": None,
}


def run(words, **more):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, check=False, **more)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words))[:300]}\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}")
    return done


def commands(source):
    """What rattle-run gives the two steps, recorded by a wrapper in the compiler's place."""
    copy = WORK / "rattle"
    shutil.rmtree(copy, ignore_errors=True)
    (copy / "build").mkdir(parents=True)
    shutil.copy(OLD / "rattle-run", copy)
    (copy / "build/release").symlink_to(OLD / "build/release")
    seen = WORK / "seen"
    shutil.rmtree(seen, ignore_errors=True)
    seen.mkdir()
    wrapper = copy / "build/rattle"
    wrapper.write_text(f"#!/bin/bash\nprintf '%s\\0' \"$@\" > {seen}/$1\nexec {OLD}/build/rattle \"$@\"\n")
    wrapper.chmod(0o755)
    run([copy / "rattle-run", "--output", seen / "made", source])
    return {step: (seen / step).read_text().split("\0")[:-1] for step in ("theorem", "verdict")}


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def timed(compiler, words):
    note = WORK / "note"
    done = run(["/usr/bin/time", "--quiet", "-f", "%e %U %S", "-o", note, compiler / "build/rattle", *words])
    wall, user, system = map(float, note.read_text().split())
    return wall, user + system, done.stderr


def files_of(folder):
    """The step's own outputs. antt's cache folder has names of its own processes."""
    return {it.name: hashlib.sha256(it.read_bytes()).hexdigest() for it in sorted(folder.iterdir()) if it.is_file()}


def main():
    for name, compiler in (("old", OLD), ("new", NEW)):
        print(name, hashlib.sha256((compiler / "build/rattle").read_bytes()).hexdigest())
    WORK.mkdir(exist_ok=True)
    differ = False
    for program, text in PROGRAMS.items():
        source = WORK / (f"{program}.rt" if text else f"{program}.rs")
        source.write_text(text or Path("tools/ci/speed/words.rs").read_text())
        both = commands(source)
        for threads in (1, 4):
            kept = {}
            for step in ("theorem", "verdict"):
                numbers = {"old": [], "new": []}
                for nth in range(ROUNDS + 1):
                    outputs = {}
                    # The order changes from round to round, so that neither always comes second.
                    for name in (("old", "new"), ("new", "old"))[nth % 2]:
                        folder = WORK / "run"
                        shutil.rmtree(folder, ignore_errors=True)
                        folder.mkdir()
                        if step == "verdict":
                            shutil.copy(kept["theorem"], folder)
                        *seconds, said = timed({"old": OLD, "new": NEW}[name], placed(both[step], folder, threads))
                        outputs[name] = (files_of(folder), said)
                        if step == "theorem" and nth == 0 and name == "old":
                            made = next(it for it in folder.iterdir() if it.suffix == ".theorem")
                            kept["theorem"] = shutil.copy(made, WORK / made.name)
                        if nth:
                            numbers[name].append(seconds)
                    if outputs["old"] != outputs["new"]:
                        differ = True
                        print("DIFFERENT:", program, step, outputs)
                old, new = (statistics.median(it[0] for it in numbers[name]) for name in ("old", "new"))
                spread = lambda name: f"{min(it[0] for it in numbers[name]):.2f} to {max(it[0] for it in numbers[name]):.2f}"
                pairs = statistics.median(a[0] - b[0] for a, b in zip(numbers["old"], numbers["new"]))
                print(f"{program}, {step}, {threads} threads: old {old:.3f} s ({spread('old')}), new {new:.3f} s ({spread('new')}), "
                      f"median of the differences in a round {1000 * pairs:.0f} ms", flush=True)
    print("some outputs differ" if differ else f"all outputs are the same bytes, and so are the messages, in {ROUNDS + 1} rounds each")
    sys.exit(differ)


main()
