#!/usr/bin/env python3
"""handover.py COMPILER CORE FOLDER TURNS: an edit just as a session takes over. How often are there two answers?

A process gives the first answer from the disk. Once the session has compiled everything it puts its own program in place of
that one, looks at all files again and says nothing, since the answer is the same. The edit comes some time after that."""
import os
import random
import select
import shutil
import subprocess
import sys
import time
from collections import Counter

compiler, core, folder, turns = os.path.realpath(sys.argv[1]), os.path.realpath(sys.argv[2]), sys.argv[3], int(sys.argv[4])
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


put("low.rt", head + "pub fn low(n: u8) -> u8 { n / 2 }")
put("app.rt", head + "fn main() -> u8 { low::low(8) + 1 }")
env = {"HOME": os.getcwd(), "PATH": os.environ["PATH"]}
words = ["--crate-name", "app", "--output", "with", "core=core.rti", "low=low.rt,core", "app=app.rt,core,low"]
subprocess.run([compiler, "build", "--unproved", "--disk-cache=on", *words], env=env, check=True, stderr=subprocess.DEVNULL)
found, stale = Counter(), Counter()
for turn in range(turns):
    child = subprocess.Popen([compiler, "build", "--unproved", "--watch", "--threads", "4", "--disk-cache=on", *words], env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

    def answer(limit):
        if select.select([child.stdout], [], [], limit)[0]:
            return child.stdout.readline().decode().strip()
        return None

    assert answer(60) == "ok"
    first, end = os.stat("with").st_ino, time.time() + 60
    while time.time() < end:
        try:
            if os.stat("with").st_ino != first:
                break
        except FileNotFoundError:
            pass
    wait = random.choice([0, 0.0002, 0.0005, 0.001, 0.002, 0.005])
    time.sleep(wait)
    number = turn % 100 + 10
    put("app.rt", head + f"fn main() -> u8 {{ low::low(8) + {number} }}")
    answers = [answer(60)]
    # What somebody gets who runs the program after the first answer.
    try:
        given = subprocess.run(["./with"], check=False).returncode
    except FileNotFoundError:
        given = "no program"
    while (it := answer(0.5)) is not None:
        answers.append(it)
    last = subprocess.run(["./with"], check=False).returncode
    assert last == number + 4, (last, number)
    found[wait, len(answers)] += 1
    if len(answers) > 1:
        stale["the new one" if given == number + 4 else given if given == "no program" else "the old one"] += 1
    child.kill()
    child.wait()
for (wait, count), times in sorted(found.items()):
    print(f"edit {wait * 1000:.1f} ms after the takeover: {count} answers, {times} times")
print("right after the first of two answers there was:", dict(stale))
