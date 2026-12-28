#!/usr/bin/env python3
"""TRIAL. The verdict (and the theorem step) of two compilers in turn, on one machine: seconds, and whether they write the same bytes.

    two.py ROUNDS NAME=FOLDER...    each a rattle/ folder with build/rattle; all use the first one's library
"""

import hashlib
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

ROUNDS = int(sys.argv[1])
MADE = {name: Path(folder).resolve() for name, folder in (it.split("=") for it in sys.argv[2:])}
OLD = MADE["old"]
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
    for name, compiler in MADE.items():
        print(name, hashlib.sha256((compiler / "build/rattle").read_bytes()).hexdigest())
    WORK.mkdir(exist_ok=True)
    differ = False
    for program, text in PROGRAMS.items():
        source = WORK / (f"{program}.rt" if text else f"{program}.rs")
        source.write_text(text or Path("tools/ci/speed/words.rs").read_text())
        both = commands(source)
        folder = WORK / "run"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        timed(OLD, placed(both["theorem"], folder, 4))
        theorem = shutil.copy(next(it for it in folder.iterdir() if it.suffix == ".theorem"), WORK)
        for threads in (1, 4):
            numbers = {name: [] for name in MADE}
            for nth in range(ROUNDS + 1):
                outputs = {}
                # Each compiler comes first, second and last equally often.
                turn = list(MADE)[nth % len(MADE):] + list(MADE)[:nth % len(MADE)]
                for name in turn if nth // len(MADE) % 2 else turn[::-1]:
                    shutil.rmtree(folder, ignore_errors=True)
                    folder.mkdir()
                    shutil.copy(theorem, folder)
                    *seconds, said = timed(MADE[name], placed(both["verdict"], folder, threads))
                    outputs[name] = (files_of(folder), said)
                    if nth:
                        numbers[name].append(seconds)
                if any(it != outputs["old"] for it in outputs.values()):
                    differ = True
                    print("DIFFERENT:", program, outputs)
            print(f"{program}, verdict, {threads} threads")
            for name, all_of in numbers.items():
                wall, cpu = zip(*all_of)
                less = [[1000 * (a[at] - b[at]) for a, b in zip(numbers["old"], all_of)] for at in (0, 1)]
                print(f"  {name:6} {statistics.median(wall):.3f} s ({min(wall):.2f} to {max(wall):.2f}), processor {statistics.median(cpu):.3f} s;"
                      f" less than old in a round: {statistics.median(less[0]):.0f} ms (mean {statistics.mean(less[0]):.1f}"
                      f" +- {statistics.stdev(less[0]) / len(less[0]) ** 0.5:.1f}), processor {statistics.mean(less[1]):.1f}"
                      f" +- {statistics.stdev(less[1]) / len(less[1]) ** 0.5:.1f}", flush=True)
    print("some outputs differ" if differ else f"all outputs are the same bytes, and so are the messages, in {ROUNDS + 1} rounds each")
    sys.exit(differ)


main()
