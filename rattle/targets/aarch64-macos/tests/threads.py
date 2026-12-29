#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Runs programs that start threads many times on a Mac, as two compilers build them: the usual one, and one with ordered loads.

    threads.py build FOLDER    on Linux, with those compilers for macOS as build/rattle and build/rattle.ordered
    threads.py run FOLDER      on one of GitHub's Macs

The programs are those of the tests in threads.txt, and start/ in its ways with threads. A verdict for a program that starts a
thread needs the compiler with ordered loads. To run the same tests with both compilers, the first part turns off verdicts in
this checkout.

`in_order` counts what a thread sees in a wrong order. With ordered loads that has to be nothing. With plain ones it has to
see something, or that nothing would be worth nothing. On GitHub's Macs, all virtual M1s, only plain messages ever come in a
wrong order. So this says nothing about atomic loads, stores and exchanges, which the proof about threads on
macOS does. No test looks for the barriers in these files, as barriers.py does on Linux: they name no functions, and the
compiler's own proofs say which words it writes.
"""

import os
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import DEVNULL, PIPE, STDOUT, TimeoutExpired, run
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
RATTLE = HERE.parents[2]
IN_ORDER = "targets/aarch64-linux/tests/in_order/in_order"
START = "targets/aarch64-macos/tests/start/start"
# How often `in_order` runs, which takes five seconds with plain loads.
LOADS = {"plain": 3, "ordered": 30}
TIMES = 200
SECONDS = 120


def tests():
    """The path of each test's script below `rattle`, without its ending."""
    lines = (HERE / "threads.txt").read_text(encoding="utf-8").splitlines()
    return [line.removeprefix("//").replace(":", "/") for line in lines if line.startswith("//")]


def build(folder):
    sys.path.insert(0, str(HERE.parents[1] / "aarch64-linux/tests"))
    from run import take, without_verdicts

    without_verdicts()
    take("rattle", "rattle.plain")
    options = ["--noshow_progress", "--norun_validations", "--define=target=aarch64-macos", "--define=library=macos"]
    labels = [f"//{path.parent}:{path.name}" for path in map(Path, [*tests(), IN_ORDER, START])]
    for loads in LOADS:
        take(f"rattle.{loads}")
        run(["bazelisk", "build", *options, *labels], cwd=RATTLE, check=True)
        for path in (IN_ORDER, START):
            (folder / loads / path).parent.mkdir(parents=True)
            shutil.copy(RATTLE / "bazel-bin" / path, folder / loads / path)
        for path in tests():
            shutil.copytree(RATTLE / f"bazel-bin/{path}.sh.runfiles/_main", folder / loads / path)
    take("rattle.plain")


def fault(command, folder, output):
    """What is wrong with one run, or an empty string."""
    with TemporaryDirectory() as own:
        env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TEST_TMPDIR": own}
        try:
            done = run(command, cwd=folder, env=env, stdin=DEVNULL, stdout=PIPE, stderr=STDOUT, timeout=SECONDS)
        except TimeoutExpired:
            return f"it took over {SECONDS} seconds"
        said = done.stdout.decode(errors="replace")
        if done.returncode == 0 and output in (None, said):
            return ""
        kept = [f"{file.name}: {file.read_text(errors='replace')[-1000:]}" for file in Path(own).glob("*") if file.is_file()]
        return "\n".join([f"status {done.returncode}: {said[-1000:]}", *kept])


def sees_order(program, loads):
    """Whether `in_order` finds what it should."""
    ended = Counter(run([program], timeout=600).returncode for _ in range(LOADS[loads]))
    print(f"in_order with {loads} loads: {ended[1]} of {LOADS[loads]} runs saw a wrong order", flush=True)
    if crashes := {status: times for status, times in ended.items() if status not in (0, 1)}:
        print(f"error: in_order crashed (status: times): {crashes}", flush=True)
        return False
    if loads == "ordered":
        return not ended[1]
    if not ended[1]:
        print("error: this Mac shows no wrong order with plain loads any more, so none with ordered loads means nothing here")
        print("  The compiler isn't at fault. Raise MESSAGES in in_order, or run this on another processor", flush=True)
    return ended[1] > 0


def main(folder):
    from run import WAYS  # which ends with an error unless this is one of GitHub's Macs

    run(["chmod", "-R", "u+rwx", folder], check=True)  # an artifact doesn't keep that
    good = True
    for loads in LOADS:
        at = folder / loads
        good &= sees_order(at / IN_ORDER, loads)
        programs = [(path, [f"./{path}.sh"], at / path, None) for path in tests()]
        programs += [(f"start {way}", [at / START, *WAYS[way][0]], folder, WAYS[way][2]) for way in ("threads", "wakes")]
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for name, *how in programs:
                found = Counter(pool.map(lambda _, how=how: fault(*how), range(TIMES)))
                print("ok   " if found[""] == TIMES else "WRONG", loads, name, f"{found.pop('', 0)} of {TIMES}", flush=True)
                for text, times in found.most_common(2):
                    print(f"{times} times: {text}", flush=True)
                good &= not found
    sys.exit(not good)


if __name__ == "__main__":
    part, at = sys.argv[1:]
    {"build": build, "run": main}[part](Path(at).resolve())
