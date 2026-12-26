#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Runs the tests that compile.py put into a folder, on ARM64, as Bazel does on x86-64.

run.py once FOLDER              runs each test that starts no thread, and lists the others in FOLDER/threaded.txt
run.py threaded FOLDER TIMES    runs each test of that list so many times, or until it fails

ARM64 may order the accesses of threads otherwise each time. strace says which tests start one, in a run of its own that
doesn't count: every program has the code that would. Each test is in one group of those printed at the end, and has
really run if it is among the passed. Anything else than that is an error, and so is a run of nothing.
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SECONDS = 300
LATE = f"it ran for more than {SECONDS} seconds\n"


def run(folder, test, under=()):
    """What went wrong, or None."""
    with tempfile.TemporaryDirectory() as scratch, tempfile.TemporaryFile() as said:
        env = {"PATH": os.environ["PATH"], "TEST_TMPDIR": scratch}
        # What a test leaves behind could hold a pipe open for ever, so this one writes to a file, and has a group.
        started = subprocess.Popen(
            [*under, "sh", test["script"]],
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=said,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            status = started.wait(SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(started.pid, signal.SIGKILL)
            started.wait()
            status = LATE
        if status == 0:
            return None
        said.seek(0)
        text = (LATE if status == LATE else "").encode() + said.read()[-3000:]
        for name in ("output", "errors"):
            if Path(scratch, name).exists():
                text += f"\n{name}:\n".encode() + Path(scratch, name).read_bytes()[-1500:]
        return text.decode(errors="replace")


def under_strace(folder, test):
    """Whether it starts a thread, and what went wrong."""
    with tempfile.NamedTemporaryFile() as calls:
        under = ["strace", "-f", "-qq", "-e", "trace=clone,clone3", "-e", "signal=none", "-o", calls.name]
        why = run(folder, test, under)
        return b"CLONE_THREAD" in calls.read(), why


def main(mode, name, often="1"):
    folder = Path(name).resolve()
    tests = json.loads((folder / "tests.json").read_text(encoding="utf-8"))["tests"]
    listed = folder / "threaded.txt"
    times = int(often)
    wrong = {}
    ran = Counter()
    groups = {"passed": [], "failed": [], "out of time": []}

    def run_unless_failed(name):
        if name in wrong:
            return
        why = run(folder, tests[name])
        if why is None:
            ran[name] += 1
        elif wrong.setdefault(name, why) is why:
            print(f"== {name} went wrong after it had passed {ran[name]} times\n{why}\n", flush=True)

    for test in tests.values():
        for program in test["programs"]:
            (folder / program).chmod(0o755)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        if mode == "once":
            traced = dict(zip(tests, pool.map(lambda test: under_strace(folder, test), tests.values())))
            groups["threaded, so not run here"] = [name for name in tests if traced[name][0]]
            listed.write_text("".join(name + "\n" for name in tests if traced[name][0]), encoding="utf-8")
            chosen = [name for name in tests if not traced[name][0]]
        else:
            chosen = listed.read_text(encoding="utf-8").split()
        list(pool.map(run_unless_failed, [name for name in chosen for _ in range(times)]))

    # One that only passes without strace may have a thread that strace didn't get to see.
    groups["left out, since it failed under strace only"] = left_out = []
    for name in chosen:
        if name in wrong:
            groups["out of time" if wrong[name].startswith(LATE) else "failed"].append(name)
        elif mode == "once" and traced[name][1] is not None:
            left_out.append(name)
        elif ran[name] == times > 0:
            groups["passed"].append(name)
    for group, names in groups.items():
        print(f"{group}: {len(names)}", *names, sep="\n  ")
    total = len(tests) if mode == "once" else len(chosen)
    print(" + ".join(f"{len(names)} {group}" for group, names in groups.items()), "=", total, "tests, each run", times, "times")
    adds_up = sorted(name for names in groups.values() for name in names) == sorted(tests if mode == "once" else chosen)
    if not adds_up:
        print("ERROR: these groups don't add up to the tests")
    if not ran:
        print("ERROR: nothing ran")
    sys.exit(not adds_up or not ran or bool(wrong) or bool(left_out))


if __name__ == "__main__":
    main(*sys.argv[1:])
