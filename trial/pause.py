#!/usr/bin/env python3
"""pause.py TREE RATTLE CORE WORK TURNS: the two cases of takeover.py about the pause after a slow look, by themselves.

It also says how long the pause takes if nothing makes the session's sleeps longer, with the processors free and all busy."""

import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
tree, rattle, core, work = (Path(it).absolute() for it in sys.argv[1:5])
spec = importlib.util.spec_from_file_location("takeover", tree / "tests/unproved/takeover.py")
takeover = importlib.util.module_from_spec(spec)
spec.loader.exec_module(takeover)
check = takeover.Check(work, rattle, core / "core")
check.edit("z.rt")
check.edit("a.rt")
start = time.monotonic()
for _ in range(250):
    time.sleep(0.004)
print(f"a sleep of 4 ms takes {(time.monotonic() - start) * 4:.2f} ms")
CASES = (("z.rt", ["--disk-cache=off"]), ("a.rt", ["--disk-cache=off", "--session-memory=1"]))
red = 0
for name, options in CASES:
    for _ in range(int(sys.argv[5])):
        try:
            if check.pause(name, options) is None:
                print(f"with {options}, this try missed the look")
        except ValueError as error:
            red += 1
            print("red:", error)
print(f"{red} red of {2 * int(sys.argv[5])}")

stop_in_wait, real = check.stop_in_wait, takeover.signal


def stop_only_once():
    """Once the session stands still in a look, `pause` never stops it again."""
    takeover.signal = real
    stop_in_wait()
    takeover.signal = SimpleNamespace(SIGCONT=real.SIGCONT, SIGSTOP=real.SIGCONT)


check.stop_in_wait = stop_only_once
for busy in (0, 2 * os.cpu_count()):
    loops = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(busy)]
    try:
        for name, options in CASES:
            print(f"with nothing but {busy} busy loops beside it:", end=" ", flush=True)
            try:
                if check.pause(name, options) is None:
                    print(f"with {options}, this try missed the look")
            except ValueError as error:
                print(error)
    finally:
        for it in loops:
            it.kill()
            it.wait()
