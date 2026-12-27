#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Starts the program of start/ on a Mac in each way that it knows, and checks what it says and how it ends.

    run.py PROGRAM

Each way runs again with all signals blocked. A process inherits that, and a panic then has to end it all the same.
"""

import os
import signal
import subprocess
import sys
import time

SECONDS = 20
FILLED = str(2 * (64 << 20) // 256) + "\n"


def closed_pipe():
    reads, writes = os.pipe()
    os.close(reads)
    return writes


# What it is called with, its status or the signal that ends it, its output, and what its errors have in them.
WAYS = {
    "hello": (["hello"], 0, "Hello from Rattled\n", ""),
    "no argument": ([], 0, "Hello from Rattled\n", ""),
    "arguments": (["arguments", "one", "", "drei ü"], 0, "one\n\ndrei ü\nset\n", ""),
    "status": (["status"], 7, "", ""),
    "memory": (["memory"], 0, FILLED, ""),
    "threads": (["threads"], 0, str(1000 * sum(range(40))) + "\n", ""),
    "panic": (["panic"], -signal.SIGILL, "", "as asked"),
    "overflow": (["overflow"], -signal.SIGTRAP, "", "ran out of stack"),
}


def start(program, arguments, **options):
    """Its status, what it said, and None if it had to be killed."""
    env = {"PATH": "/usr/bin:/bin", "RATTLED_TEST": "set"}
    try:
        done = subprocess.run(
            [program, *arguments], env=env, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=SECONDS, **options
        )
    except subprocess.TimeoutExpired:
        return None
    return done.returncode, (done.stdout or b"").decode(), done.stderr.decode()


def main(program):
    program = os.path.abspath(program)
    os.chmod(program, 0o755)
    wrong = ran = 0

    def check(name, got, status, output, errors):
        nonlocal wrong, ran
        ran += 1
        good = got is not None and got[0] == status and got[1] == output and errors in got[2] and (errors or not got[2])
        wrong += not good
        print("ok   " if good else "WRONG", name, "" if good else got, flush=True)

    for blocked in (False, True):
        signal.pthread_sigmask(signal.SIG_SETMASK, signal.valid_signals() if blocked else [])
        # Whether what this starts really inherits that, by another program's word.
        ask = "import signal; print(signal.SIGILL in signal.pthread_sigmask(signal.SIG_BLOCK, []))"
        said = start(sys.executable, ["-c", ask], stdout=subprocess.PIPE)
        check(f"a program finds SIGILL {'' if blocked else 'not '}blocked", said, 0, f"{blocked}\n", "")
        for name, (arguments, status, output, errors) in WAYS.items():
            before = time.monotonic()
            said = start(program, arguments, stdout=subprocess.PIPE)
            if status < 0 and time.monotonic() - before > 1:
                said = None  # it has to end at once
            check(name + (", all signals blocked" if blocked else ""), said, status, output, errors)
    signal.pthread_sigmask(signal.SIG_SETMASK, [])

    # The start ignores SIGPIPE, so a closed pipe is an error of the write, and `println!` panics.
    writes = closed_pipe()
    check("closed pipe", start(program, ["hello"], stdout=writes), -signal.SIGILL, "", "pipe")
    os.close(writes)
    # Without standard descriptors it opens /dev/null.
    closed = subprocess.run(["/bin/sh", "-c", '"$0" status <&- >&- 2>&-', program], timeout=SECONDS, check=False)
    check("closed descriptors", (closed.returncode, "", ""), 7, "", "")

    print(f"{ran} starts, {wrong} wrong")
    sys.exit(bool(wrong) or not ran)


if __name__ == "__main__":
    main(*sys.argv[1:])
