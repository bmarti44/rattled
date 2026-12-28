#!/usr/bin/env python3
"""TRIAL. What a proof from nothing costs, for several commits, one after the other in turns.

    cost.py BASE OUT SIZE FORM    BASE has a folder for each commit, with its rattle/ in it
"""

import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

BASE, OUT = (Path(it).resolve() for it in sys.argv[1:3])
SIZE = sys.argv[3]
# "plain" is the same program without the dialect, as tools/ci/speed.py writes it: a confined crate.
FORM = sys.argv[4]
SPEED = Path(__file__).resolve().parent.parent / "tools/ci/speed"
WORK = Path("/tmp/cost")
ROUNDS = 25
RATE = 4999
ADDED = """
mod added {
    fn low(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        // first
        x + 1
    }

    pub fn high(x: usize) -> usize
        requires { x < 100 }
        ensures { x < result }
    {
        low(x)
    }
}
"""
CALL = """    let count = std::env::args().count();
    if count < 100 && added::high(count) == 77 {
        return;
    }
"""
EDITS = {
    "nothing": None,
    "body": ("        x + 1\n", "        x + 2\n"),
    "contract": ("ensures { x < result }", "ensures { result ≡ x + 1 }"),
    "comment": ("// first", "// other"),
    "line above": ("#![dialect(Rust)]\n", "#![dialect(Rust)]\n// One more line.\n"),
    "body of 20 lines": ("sum += 0.5 * body.mass", "sum += 0.25 * body.mass"),
}


def said(*words, **more):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words))[:400]}\nstatus {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
    return done.stdout


def fresh(name):
    folder = WORK / name
    subprocess.run(["sudo", "rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    return folder


def program():
    names = sorted(it.stem for it in SPEED.glob("*.rs"))
    if SIZE == "empty":
        return "#![dialect(Rust)]\nfn main() {}\n"
    if SIZE == "small":
        text = (SPEED / "bodies.rs").read_text()
        head, body = text.split("pub fn main() {\n")
        text = head + "pub fn main() {\n" + CALL + body
    else:
        copies = 1 if SIZE == "medium" else 10
        modules = [f"{name}_{copy}" for copy in range(copies) for name in names]
        text = "".join(f"mod {it} {{\n{(SPEED / it.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for it in modules)
        calls = "".join(f"    if chosen == {number} {{\n        {it}::main();\n    }}\n" for number, it in enumerate(modules, 1))
        text += "fn main() {\n    let chosen = std::env::args().count();\n" + CALL + calls + "}\n"
    # The attribute of a crate comes behind its `//!` lines.
    head = re.match(r"((?://.*\n|\n)*)", text)[1] if SIZE == "small" else ""
    if FORM == "plain":
        text = re.sub(r"^( *).*// plain: (.*)$", r"\1\2", text, flags=re.MULTILINE)
        text = text.replace("fn main() {\n    let chosen", "#[unconfined]\nfn main() {\n    let chosen")
        return text + ADDED
    return head + "#![dialect(Rust)]\n" + text[len(head):] + ADDED


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def measured(real, words):
    numbers = WORK / "numbers"
    said("/usr/bin/time", "--quiet", "-f", "%e %U %S %M", "-o", numbers, real, *words)
    seconds, user, system, kib = map(float, numbers.read_text().split())
    return seconds, user + system, kib / 1024


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    source = fresh("programs") / f"{SIZE}.rt"
    source.write_text(program())
    variants, steps = sorted(it.name for it in BASE.iterdir()), {}
    for name in variants:
        rattle, copy = BASE / name / "rattle", WORK / name
        (copy / "build").mkdir(parents=True)
        shutil.copy(rattle / "rattle-run", copy / "rattle-run")
        (copy / "build/release").symlink_to(rattle / "build/release")
        wrapper = copy / "build/rattle"
        wrapper.write_text(f"""#!/bin/bash
printf '%s\\0' "$@" > "$ARGUMENTS/$1"
exec {rattle}/build/rattle "$@"
""")
        wrapper.chmod(0o755)
        folder = fresh(f"arguments-{name}")
        said(copy / "rattle-run", "--output", folder / "made", source, env={**os.environ, "ARGUMENTS": str(folder)})
        steps[name] = {it: (folder / it).read_text().split("\0")[:-1] for it in ("theorem", "verdict")}
    all_of = collections.defaultdict(list)
    for turn in range({"small": 15, "medium": 10, "large": 5}[SIZE]):
        for offset in range(len(variants)):
            name = variants[(turn + offset) % len(variants)]
            folder = fresh("clean")
            for step in ("theorem", "verdict"):
                all_of[name, step].append(measured(BASE / name / "rattle/build/rattle", placed(steps[name][step], folder, 4)))
    for step in ("theorem", "verdict"):
        for name in variants:
            own, first = all_of[name, step], all_of[variants[0], step]
            for number, what in enumerate(("seconds", "processor", "MiB")):
                share = [100 * (b[number] / a[number] - 1) for a, b in zip(first, own)]
                spread = statistics.stdev(share) / len(share) ** 0.5
                print(f"{SIZE}, {step}, {name}: {what} {statistics.median(it[number] for it in own):.2f}, "
                      f"{statistics.mean(share):+.2f} % +- {2 * spread:.2f} against the first", flush=True)
    (OUT / f"{SIZE}.json").write_text(json.dumps({" ".join(key): it for key, it in all_of.items()}))


if __name__ == "__main__":
    main()
