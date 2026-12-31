#!/usr/bin/env python3
"""handover.py COMPILER CORE FOLDER TURNS: an edit just as a session takes over. How often are there two answers, or none?

A process gives the first answer from the disk. Once the session has compiled everything it puts its own program in place of
that one, looks at all files again and says nothing, since the answer is the same. The edit comes $WAITS seconds after that.
Every second edit has a mistake, so that its answer is another one. After each edit this asks: was there an answer at all, is
the last one about this edit, and is the program that of the edit, or gone if that has a mistake?"""

import os
import random
import select
import shutil
import subprocess
import sys
import time
from collections import Counter

compiler, core, folder, turns = os.path.realpath(sys.argv[1]), os.path.realpath(sys.argv[2]), sys.argv[3], int(sys.argv[4])
WAITS = [float(it) for it in os.environ.get("WAITS", "0 0.0002 0.0005 0.001 0.002 0.005").split()]
shutil.rmtree(folder, ignore_errors=True)
os.makedirs(folder)
os.chdir(folder)
for kind in ("rti", "rtc", "rtg", "rts"):
    shutil.copy(f"{core}/core.{kind}", ".")
head = "#![allow(unproved_code)] "


def put(name, text):
    with open("next", "w") as file:
        file.write(text)
    os.rename("next", name)


def answer(limit):
    if select.select([child.stdout], [], [], limit)[0]:
        return child.stdout.readline().decode().strip()
    return None


def gives():
    try:
        return subprocess.run(["./with"], check=False).returncode
    except FileNotFoundError:
        return "no program"


put("low.rt", head + "pub fn low(n: u8) -> u8 { n / 2 }")
env = {"HOME": os.getcwd(), "PATH": os.environ["PATH"]}
words = ["--crate-name", "app", "--output", "with", "core=core.rti", "low=low.rt,core", "app=app.rt,core,low"]
build = [compiler, "build", "--unproved", "--disk-cache=on"]
answers_at, edits, wrong = Counter(), 0, Counter()
for turn in range(turns):
    put("app.rt", head + "fn main() -> u8 { low::low(8) + 1 }")
    if turn == 0:
        subprocess.run([*build, *words], env=env, check=True, stderr=subprocess.DEVNULL)
    child = subprocess.Popen([*build, "--watch", "--threads", "4", *words], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, bufsize=0)
    if (first := answer(60)) != "ok":
        raise SystemExit(f"turn {turn}: the first answer is {first}")
    known, end = os.stat("with").st_ino, time.time() + 60
    while True:
        try:
            if os.stat("with").st_ino != known:
                break
        except FileNotFoundError:
            pass
        if time.time() > end:
            raise SystemExit(f"turn {turn}: the session never took over")
    wait = WAITS[turn // 2 % len(WAITS)]
    time.sleep(wait)
    number, has_mistake = random.randrange(10, 110), turn % 2 == 1
    put("app.rt", head + f"fn main() -> u8 {{ low::low(8) + {number} {'+ ' if has_mistake else ''}}}")
    edits += 1
    said = []
    while (it := answer(60 if not said else 1)) is not None:
        said.append(it)
    answers_at[wait, len(said)] += 1
    expected, program = ("failed", "no program") if has_mistake else ("ok", number + 4)
    if not said:
        wrong["no answer at all"] += 1
    elif said[-1] != expected:
        wrong["the last answer isn't about the edit"] += 1
    if (found := gives()) != program:
        wrong["the program isn't that of the edit"] += 1
        print(f"turn {turn}: {said}, the program gives {found}, and not {program}")
    child.kill()
    child.wait()
for (wait, count), times in sorted(answers_at.items()):
    print(f"edit {wait * 1000:.1f} ms after the takeover: {count} answers, {times} times")
for what in ("no answer at all", "the last answer isn't about the edit", "the program isn't that of the edit"):
    print(f"{what}: {wrong[what]} of {edits} edits")
sys.exit(sum(wrong.values()) > 0)
