#!/usr/bin/env python3
"""sides.py PART: runs the old and the new form of the session tests side by side, and says which cases failed.

busy     both targets of both forms at once, beside 12 busy loops, as in the run that failed. Many times.
held     the session gets no processor time for 3 seconds after its first answer
slow     each comparison takes 6 seconds longer, so that a save is due before it ends
planted  the compiler has a fault, and the new form has to say so

busy and held have to be red with the old form, or they show nothing. The new form has to be green in all but `planted`."""

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

part = sys.argv[1]
work = Path(os.environ["WORK"])
root = Path(__file__).resolve().parents[1]
compiler = work / ("planted" if part == "planted" else "own") / "rattle"
trees = {"old": work / "old", "new": work / "new"}
for form, tree in trees.items():
    if not tree.exists():
        scripts = root / "trial/old" if form == "old" else root / "rattle/tests/unproved"
        subprocess.run([sys.executable, root / "trial/trees.py", scripts, compiler.parent / "core", tree], check=True)
    # What the test compares changes with the text of this file alone.
    print(form, subprocess.run(["sha256sum", tree / "tests/unproved/kept_sessions.sh"], capture_output=True, text=True).stdout.split()[0])

failures, runs = Counter(), Counter()
# In the whole target, the functions before this one have filled the cache.
FIRST = {"meanwhile": "check 1 any; "}


def start(form, name, words, **extra):
    folder = work / "runs" / f"{part}-{name}-{form}"
    folder.mkdir(parents=True)
    env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], "RATTLE": str(compiler), **extra}
    log = (folder / "log").open("wb")
    script = trees[form] / "tests/unproved/kept_sessions.sh"
    return form, name, folder, time.time(), subprocess.Popen(
        ["bash", script, folder / "work", *words], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)


def finish(started):
    """Counts the cases that failed, each once for a run."""
    red = {}
    for form, name, folder, began, child in started:
        try:
            status = child.wait(timeout=max(1, began + 1500 - time.time()))
        except subprocess.TimeoutExpired:
            child.kill()
            status = "timeout"
        kind = re.sub(r"-\d+$", "", name)
        runs[form, kind] += 1
        took = time.time() - began
        text = (folder / "log").read_text(errors="replace")
        found = re.findall(r"^in the case '(.*)' with (\d) threads: (.*)$", text, re.M)
        if status != 0:
            failures[form, kind, "(any)"] += 1
        for line in {f"{case}: {what}" for case, _, what in found} or ({f"status {status}: {text[-300:]}"} if status else set()):
            failures[form, kind, line] += 1
        red[form, name] = [status, [f"{case}: {what}" for case, _, what in found]]
        print(f"{form} {name}: status {status} after {took:.0f} s" + "".join(f"\n    {case}: {what}" for case, _, what in found), flush=True)
        if status != 0:
            told = (folder / "work/told").read_text(errors="replace").splitlines() if (folder / "work/told").exists() else []
            (folder / "told").write_text("\n".join(told))
        subprocess.run(["rm", "-rf", folder / "work"], check=False)
    return red


problems = []
if part == "busy":
    loops = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(12)]
    end = time.time() + 60 * int(os.environ.get("MINUTES", "40"))
    turn = 0
    while time.time() < end:
        turn += 1
        finish([start(form, f"{target}-{turn}", [target]) for target in ("first", "within") for form in trees])
    for it in loops:
        it.kill()
elif part in ("held", "slow"):
    cases = {"held": ["first_answer", "meanwhile", "pauses", "damaged"],
             "slow": ["first_answer", "pauses", "in_vain", "said_once", "of_no_use", "replaced"]}[part]
    extra = {"LATE": "3"} if part == "held" else {"SLOW": "6"}
    for turn in range(1, 6 if part == "held" else 4):
        for case in cases:
            finish([start(form, f"{case}-{turn}", ["first"], CASES=FIRST.get(case, "") + case, **extra) for form in trees])
else:
    # What each fault does, and the functions that have to see it.
    for plant, cases in {
        "none": ["first_answer", "meanwhile", "pauses", "watched_meanwhile", "in_vain", "damaged", "of_no_use"],
        "never_over": ["first_answer", "meanwhile", "pauses", "watched_meanwhile"],
        "at_once": ["first_answer", "pauses", "in_vain", "damaged", "of_no_use"],
        "saves_mistakes": ["pauses"],
        "repeats": ["first_answer", "pauses"],
        "never_done": ["first_answer", "meanwhile", "pauses", "watched_meanwhile"],
    }.items():
        for case in cases:
            red = finish([start(form, f"{plant}-{case}-1", ["first"], CASES=FIRST.get(case, "") + case, PLANT=plant)
                          for form in trees if form == "new" or case != "watched_meanwhile"])
            status, _ = red["new", f"{plant}-{case}-1"]
            if (status == 0) != (plant == "none") or status == "timeout":
                problems.append(f"with the fault {plant}, the new form of {case} ends with {status}")

lines = [f"## {part}, on {os.uname().machine}", "", "| Form | What ran | Red runs | Case |", "|---|---|---|---|"]
for (form, kind), count in sorted(runs.items()):
    lines.append(f"| {form} | {kind} | {failures[form, kind, '(any)']} of {count} | |")
    for (of, what, case), times in sorted(failures.items()):
        if (of, what) == (form, kind) and case != "(any)":
            lines.append(f"| | | {times} | {case[:300].replace('|', '/')} |".replace("\n", " "))
new = sum(count for (form, _, case), count in failures.items() if form == "new" and case == "(any)")
old = sum(count for (form, _, case), count in failures.items() if form == "old" and case == "(any)")
if part != "planted":
    if new:
        problems.append(f"the new form is red in {new} runs")
    if not old:
        problems.append("the old form is never red, so this shows nothing")
lines += ["", "PASS" if not problems else "FAIL: " + "; ".join(problems)]
print("\n".join(lines))
with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as file:
    file.write("\n".join(lines) + "\n")
(work / "runs" / f"{part}.json").write_text(json.dumps({"runs": [[*key, count] for key, count in runs.items()], "failures": [[*key, count] for key, count in failures.items()]}, indent=1))
sys.exit(bool(problems))
