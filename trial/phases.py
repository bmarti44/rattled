#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. Which phase of a fresh theorem step takes how long, and which of them a held library could spare.

    phases.py OLD NEW     as for session.py
"""

import os
import sys
from pathlib import Path

SOURCE = (Path(__file__).resolve().parent / "session.py").read_text()
sys.argv[3:] = ["small"]
scope = {"__name__": "session", "__file__": __file__}
exec(compile(SOURCE.replace("\n\nmain()\n", "\n"), "session.py", "exec"), scope)
PLACE, WORK, OLD, NEW = (scope[it] for it in ("PLACE", "WORK", "OLD", "NEW"))
step, commands = scope["step"], scope["commands"]
os.environ["TRIAL_PHASES"] = "1"


def phases(words, threads, start, fails):
    seconds, _, said, _ = step(NEW, words, threads, start=start, fails=fails)
    found = [line.split("\t")[1:] for line in said.splitlines() if line.startswith("phase\t")]
    times, before = {}, 0.0
    for what, at in found:
        times[what] = float(at) - before
        before = float(at)
    times["outside of the marks"] = seconds - before
    times["ALL"] = seconds
    return times


def table(name, words, start=None, fails=False, rounds=7):
    for threads in (1, 4):
        phases(words, threads, start, fails)
        all_ = [phases(words, threads, start, fails) for _ in range(rounds)]
        print(f"== {name}, {threads} threads, ms: median (least to most) of {rounds}")
        for what in all_[0]:
            ours = sorted(1000 * it.get(what, 0) for it in all_)
            print(f"   {ours[len(ours) // 2]:8.0f} ({ours[0]:.0f} to {ours[-1]:.0f})  {what}")
        sys.stdout.flush()


def main():
    PLACE.mkdir(exist_ok=True)
    scope["shutil"].rmtree(WORK, ignore_errors=True)
    (WORK / "programs").mkdir(parents=True)
    (PLACE / "plan").write_text("")
    texts = {"empty": "fn main() {}\n", **scope["texts"]()}
    programs = {}
    for name in ("empty", "small", "medium", "large"):
        source = WORK / "programs" / f"{name}.rs"
        source = source.with_suffix(".rt")
        source.write_text(texts[name])
        programs[name] = (source, commands(source))
    scope["adopt"](programs["small"][1])
    table("empty, from nothing", programs["empty"][1])
    for name in ("small", "medium", "large"):
        source, words = programs[name]
        text, old = source.read_text(), "        x + 1\n"
        run, warm = WORK / "run", WORK / f"warm-{name}"
        for nth, it in enumerate(("        x + 2\n", "        x + 3\n", "        x + 2\n")):
            source.write_text(text.replace(old, it))
            step(NEW, words, 4, start=run if nth else None)
        scope["run"](["cp", "-a", run, warm])
        rounds = {"small": 7, "medium": 3, "large": 1}[name]
        source.write_text(text)
        table(f"{name}, after an edit of one body", words, warm, rounds=rounds)
        source.write_text(text.replace(old, "        x\n"))
        said = step(NEW, words, 4, start=warm, fails=True)[2]
        print("a proof that fails says:", next((it for it in said.splitlines() if it.startswith("error")), "NOTHING")[:300])
        table(f"{name}, after an edit whose proof fails", words, warm, fails=True, rounds=rounds)
        source.write_text(text)


main()
