#!/usr/bin/env python3
"""TRIAL. How long a process that goes on takes to tell a mistake, and then to check the mended program.

    typos.py BASE OUT SIZE    BASE has a folder for each commit, with its rattle/ in it
"""

import collections
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.argv.append("dialect")
import table

SIZE, WORK, BASE = table.SIZE, table.WORK, table.BASE
STATED = table.STATED + """
mod told {
    pub fn below(x: usize) -> usize
        ensures { specs.IsBelow result x }
    {
        x / 2
    }
}
"""
SPECS = """from Prim.Native.Nat use ℕ, ◌≤◌, ◌<◌

abbrev pub IsBelow : ℕ → ℕ → Type 0
IsBelow a b = a ≤ b
"""
MISTAKES = {
    "nothing changed": ("src/main.rt", "", "", "ok"),
    "a typo in the source": ("src/main.rt", "        x + 1\n", "        x + + 1\n", "failed"),
    "a wrong type in the source": ("src/main.rt", "        x + 1\n", "        true\n", "failed"),
    "a body that is wrong": ("src/main.rt", "        x + 1\n", "        x\n", "failed"),
    "a contract that is wrong": ("src/main.rt", "ensures { x < result }\n    {\n        // first", "ensures { x + 1 < result }\n    {\n        // first", "failed"),
    "a typo in specs/": ("specs/Lib.antt", "IsBelow a b = a", "nonsense\nIsBelow a b = a", "failed"),
    "a wrong name in specs/": ("specs/Lib.antt", "a ≤ b", "a ≤ c", "failed"),
    "a bound in specs/ that is wrong": ("specs/Lib.antt", "a ≤ b", "a < b", "failed"),
    "a typo in proofs/": ("proofs/Lib.antt", "λ _. refl", "λ _. (refl", "failed"),
    "a wrong name in proofs/": ("proofs/Lib.antt", "λ _. refl", "λ _. known", "failed"),
    "a proof that is wrong": ("proofs/Lib.antt", "λ _. refl", "λ known. known", "failed"),
}


def main():
    table.OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    variants, real = sorted(it.name for it in BASE.iterdir()), {}
    program = table.fresh("mistaken") / f"{SIZE}_wrong"
    counted = "    let count = std::env::args().count();\n"
    text = table.program().replace(counted, counted + "    if count > 1000 && shown::same(count) + told::below(count) == 0 {\n        return;\n    }\n", 1)
    whole = {"src/main.rt": text + STATED, "specs/Lib.antt": SPECS, "proofs/Lib.antt": table.PROOF.replace("NAME", program.name)}
    for file, it in whole.items():
        (program / file).parent.mkdir(parents=True, exist_ok=True)
        (program / file).write_text(it)
    lines = sum(it.count("\n") for it in whole.values())
    sessions, logs, times, made = {}, {}, collections.defaultdict(list), collections.defaultdict(list)
    for name in variants:
        rattle, copy = BASE / name / "rattle", WORK / name
        (copy / "build").mkdir(parents=True)
        shutil.copy(rattle / "rattle-run", copy / "rattle-run")
        (copy / "build/release").symlink_to(rattle / "build/release")
        (copy / "build/rattle").write_text(f"""#!/bin/bash
printf '%s\\0' "$@" > "$ARGUMENTS/$1"
exec {rattle}/build/rattle "$@"
""")
        (copy / "build/rattle").chmod(0o755)
        real[name] = rattle / "build/rattle"
        words = table.step_of(name, program, table.fresh(f"arguments-{name}"))
        words = table.placed([it for it in words if it != "--keeps-proofs"], table.fresh(f"session-{name}"), 4)
        logs[name] = WORK / f"errors-{name}"
        sessions[name] = subprocess.Popen([str(real[name]), words[0], "--incremental", *words[1:]], stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=logs[name].open("w"), text=True, bufsize=1)

    def answer(name, wanted, row):
        told = {}
        while (line := sessions[name].stdout.readline().rstrip("\n")) not in ("ok", "failed", ""):
            title, _, names = line.partition(":")
            told[title] = names.split()
        if line != wanted:
            sys.exit(f"{row}: {name} said `{line}`, not `{wanted}`: {logs[name].read_text()[-3000:]}")
        return tuple(len(told.get(it, [])) for it in ("made", "again"))

    for name in variants:
        since = time.monotonic()
        count = answer(name, "ok", "the first check")
        print(f"TYPOS {SIZE}, {lines} lines, {name}, the first check: {time.monotonic() - since:.2f} s, (made, again) {count}", flush=True)
    for row, (file, old, new, outcome) in MISTAKES.items():
        wrong = whole[file].replace(old, new, 1) if old else whole[file]
        if old and wrong == whole[file]:
            sys.exit(f"no edit: {row}")
        for turn in range({"small": 7, "medium": 5, "large": 4}[SIZE]):
            for what, now, wanted in (("the mistake", wrong, outcome), ("mended", whole[file], "ok")):
                (program / file).write_text(now)
                places = {name: logs[name].stat().st_size for name in variants}
                for name in variants if turn % 2 else variants[::-1]:
                    since = time.monotonic()
                    sessions[name].stdin.write("\n")
                    sessions[name].stdin.flush()
                    made[row, what, name].append(answer(name, wanted, row))
                    times[row, what, name].append(time.monotonic() - since)
                if turn == 0 and wanted == "failed":
                    said = {name: logs[name].read_bytes()[places[name]:].decode() for name in variants}
                    print(f"SAID {row}: the same from both: {len(set(said.values())) == 1}\n{said[variants[-1]][:500]}", flush=True)
        for what in ("the mistake", "mended"):
            parts = []
            for name in variants:
                own = times[row, what, name]
                counts = collections.Counter(made[row, what, name]).most_common()
                parts.append(f"{name} {statistics.median(own):.2f} s ({min(own):.2f} to {max(own):.2f}, {len(own)}), (made, again) {counts}")
            print(f"TYPOS {SIZE}, {row}, {what}: {'; '.join(parts)}", flush=True)
    for name, it in sessions.items():
        most = re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{it.pid}/status").read_text())
        print(f"TYPOS {SIZE}, {name}, most memory: {int(most[1]) // 1024} MiB", flush=True)
        it.stdin.close()
        it.wait()


if __name__ == "__main__":
    main()
