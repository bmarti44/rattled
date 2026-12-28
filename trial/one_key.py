#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. What a step after an edit of one body pays for asking whether the library is unchanged and undamaged.

    one_key.py OLD NEW ROUNDS [SIZE...]

OLD is a rattle/ folder with a compiler and the library that it proved. NEW's compiler can leave the questions out
(`leaves_out` in antt-elab's trial.rs), so all cases but the first are one binary. The cases take turns.
"""

import hashlib
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

OLD, NEW = (Path(it).resolve() for it in sys.argv[1:3])
ROUNDS, SIZES = int(sys.argv[3]), sys.argv[4:] or ["small"]
PLACE = Path("/tmp/antt-trial")
WORK = Path("/tmp/one-key")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.argv[1:] = [str(OLD), "/tmp/unused", "small"]
import edits  # noqa: E402


def step(compiler, words, folder, threads, leaves_out=""):
    (PLACE / "leave-out").write_text(leaves_out)
    words = edits.placed(words, folder, threads)
    note = WORK / "note"
    done = subprocess.run(["/usr/bin/time", "--quiet", "-f", "%e %U %S", "-o", note, compiler / "build/rattle", *words],
                          capture_output=True, text=True, errors="replace", check=False)
    if done.returncode:
        sys.exit(f"{leaves_out or 'nothing'} left out, status {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
    wall, user, system = map(float, note.read_text().split())
    outputs = {it.name: hashlib.sha256(it.read_bytes()).hexdigest() for it in folder.iterdir() if it.is_file()}
    return wall, user + system, (outputs, done.stderr)


def copied(source, target):
    shutil.rmtree(target, ignore_errors=True)
    subprocess.run(["cp", "-a", source, target], check=True)
    return target


def commands(source):
    copy, seen = WORK / "rattle", WORK / "seen"
    for it in (copy, seen):
        shutil.rmtree(it, ignore_errors=True)
    (copy / "build").mkdir(parents=True)
    seen.mkdir()
    shutil.copy(OLD / "rattle-run", copy)
    (copy / "build/release").symlink_to(OLD / "build/release")
    wrapper = copy / "build/rattle"
    wrapper.write_text(f"#!/bin/bash\nprintf '%s\\0' \"$@\" > {seen}/$1\nexec {OLD}/build/rattle \"$@\"\n")
    wrapper.chmod(0o755)
    subprocess.run([copy / "rattle-run", "--output", seen / "made", source], check=True, capture_output=True)
    return {it: (seen / it).read_text().split("\0")[:-1] for it in ("theorem", "verdict")}


def main():
    PLACE.mkdir(exist_ok=True)
    (PLACE / "plan").write_text("")
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir()
    same = True
    for size in SIZES:
        edits.SIZE = size
        text = edits.program()
        source = WORK / f"{size}.rt"
        source.write_text(text)
        steps = commands(source)
        run = WORK / "run"
        run.mkdir()
        step(OLD, steps["theorem"], run, 4)
        form = re.compile(rb"src-[0-9a-f]+\.bid-[0-9a-f]+")
        found = {it for path in run.rglob("*.oantt") for it in form.findall(path.read_bytes())}
        if len(found) != 1:
            sys.exit(f"the checked files name {len(found)} builds")
        (PLACE / "build").write_bytes(found.pop())
        # AnTT keeps records of single declarations only from its second proof in a folder on, so the files are made warm.
        step(OLD, steps["verdict"], run, 4)
        for other in ("        x + 3\n", "        x + 1\n"):
            source.write_text(text.replace("        x + 1\n", other))
            for it in ("theorem", "verdict"):
                step(OLD, steps[it], run, 4)
        warm = copied(run, WORK / "warm")
        old, new = edits.EDITS["body"]
        source.write_text(text.replace(old, new, 1))
        step(OLD, steps["theorem"], run, 4)
        before = {"theorem": warm, "verdict": copied(run, WORK / "ready")}
        library = "scan lists reads sums"
        cases = {
            "the old build": (OLD, ""),
            "all asked": (NEW, ""),
            "no scan": (NEW, "scan"),
            "no lists": (NEW, "lists"),
            "no reads, no sums": (NEW, "reads sums"),
            "none of the library": (NEW, library),
            "none at all but the program's": (NEW, f"{library} own={size}"),
        }
        for name in ("verdict", "theorem"):
            for threads in (1, 4):
                numbers = {it: [] for it in cases}
                expected = None
                for nth in range(ROUNDS + 1):
                    turn = list(cases)[nth % len(cases):] + list(cases)[:nth % len(cases)]
                    for case in turn if nth % 2 else turn[::-1]:
                        compiler, left = cases[case]
                        *seconds, outputs = step(compiler, steps[name], copied(before[name], run), threads, left)
                        expected = expected or outputs
                        if outputs != expected:
                            same = False
                            print(f"   DIFFERENT: {case}", [it for it in outputs[0] if outputs[0][it] != expected[0].get(it)], outputs[1][:500])
                        if nth:
                            numbers[case].append(seconds)
                print(f"{size}, {name} after a body edit, {threads} threads")
                base = numbers["all asked"]
                for case, all_of in numbers.items():
                    wall, cpu = zip(*all_of)
                    less = [a[0] - b[0] for a, b in zip(base, all_of)]
                    print(f"   {case:30} {statistics.median(wall):.3f} s ({min(wall):.2f} to {max(wall):.2f}), processor {statistics.median(cpu):.2f} s;"
                          f" less than with all asked: {1000 * statistics.mean(less):.0f} ms +- {1000 * statistics.stdev(less) / len(less) ** 0.5:.0f},"
                          f" {100 * statistics.mean(less) / statistics.mean(it[0] for it in base):.1f}%", flush=True)
    print("all outputs and messages are the same" if same else "SOME OUTPUTS DIFFER")
    sys.exit(not same)


main()
