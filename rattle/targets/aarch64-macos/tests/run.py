#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Starts the program of start/ on a Mac in each way that it knows, and checks what it says and how it ends.

    run.py PROGRAM

Each way runs again with all signals blocked. A process inherits that, and a panic then has to end it all the same.

No run shows these yet, and only their contracts fix them: that a thread is detached, that the page below the room for
libSystem's functions can't be used, how large that room is, that a mapping can't grow, that a status is cut to 8 bits,
and that a wait with a limit ends in time. Nor does one start another program, or try std's own calls.
"""

import errno
import os
import resource
import signal
import subprocess
import sys
import tempfile
import threading
import time

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("error: this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml")

SECONDS = 20
FILLED = str(2 * (64 << 20) // 256) + "\n"


def closed_pipe():
    reads, writes = os.pipe()
    os.close(reads)
    return writes


def summed(texts):
    """What the program says of these."""
    total = 0
    for text in texts:
        for byte in text.encode() + b"\1":
            total = (total * 31 + byte) % 2**64
    return f"{len(texts)} {total}\n"


# What it is called with, its status or the signal that ends it, its output, and what its errors have in them.
WAYS = {
    "hello": (["hello"], 0, "Hello from Rattled\n", ""),
    "no argument": ([], 0, "Hello from Rattled\n", ""),
    "arguments": (["arguments", "one", "", "drei ü"], 0, "one\n\ndrei ü\nset\n", ""),
    "inputs": (["inputs", "one", "", "drei ü"], 0, summed(["one", "", "drei ü"]) + summed([]), ""),
    "status": (["status"], 7, "", ""),
    "memory": (["memory"], 0, FILLED, ""),
    "threads": (["threads"], 0, str(1000 * sum(range(40))) + "\n", ""),
    "wakes": (["wakes"], 0, "5\n", ""),
    "panic": (["panic"], -signal.SIGILL, "", "as asked"),
    "overflow": (["overflow"], -signal.SIGTRAP, "", "ran out of stack"),
}


def start(program, arguments, env=None, **options):
    """Its status, what it said, and None if it had to be killed."""
    if env is None:
        env = {"PATH": "/usr/bin:/bin", "RATTLED_TEST": "set"}
    try:
        done = subprocess.run(
            [program, *arguments], env=env, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=SECONDS, **options
        )
    except subprocess.TimeoutExpired:
        return None
    return done.returncode, (done.stdout or b"").decode(), done.stderr.decode()


def many(size):
    """That many bytes in arguments of one letter each, so that the pointers take the most."""
    return ["x"] * (size // 10), {}


# The stack's soft limits.
LIMITS = (32 << 10, 64 << 10, 128 << 10, 256 << 10, 1 << 20, 8 << 20)

# How much more of the stack macOS's loader may need for our program than for a C program that does nothing.
LOADERS_BYTES = 4096

# How the bytes lie: in one argument, in many, or in variables.
SHAPES = {
    "one argument": lambda size: (["a" * size], {}),
    "short arguments": many,
    "variables": lambda size: (["", "b"], {f"V{i}": "c" * (size // 4) for i in range(4)}),
}


def start_with(program, arguments, env, limit):
    """What `start` gives, and None if macOS doesn't take so much. `limit` is the stack's."""
    hard = resource.getrlimit(resource.RLIMIT_STACK)[1]

    def lower():
        resource.setrlimit(resource.RLIMIT_STACK, (limit, hard))

    try:
        return start(program, ["inputs", *arguments], env=env, stdout=subprocess.PIPE, preexec_fn=lower)
    except OSError as error:
        if error.errno != errno.E2BIG:
            raise
        return None


def most_taken(program, shape, limit):
    """The most bytes in this shape with which the program doesn't crash. macOS puts them on the stack, and its loader
    crashes if they leave too little of it, before the program's own code runs."""
    taken, refused = -1, 1 << 21
    while refused - taken > 1:
        size = (taken + refused) // 2
        said = start_with(program, *shape(size), limit)
        if said is None or said[0] in (-signal.SIGSEGV, -signal.SIGBUS, -signal.SIGKILL):
            refused = size
        else:
            taken = size
    return taken


def try_inputs(program, check):
    """The start copies the arguments and the environment onto the stack. If that has no room, it says so."""
    # Whether a null's place was zero before depends on whether its number is odd.
    for others in range(4):
        for variables in (0, 1, 2, 5, 20):
            env = {f"V{i}": "c" for i in range(variables)}
            said = start(program, ["lists", *"abc"[:others]], env=env, stdout=subprocess.PIPE)
            check(f"lists of {2 + others} arguments and {variables} variables", said, 0, f"{variables} true\n", "")

    with tempfile.TemporaryDirectory() as folder:
        least = f"{folder}/least"
        source = "int main(void) { return 0; }"
        subprocess.run(["cc", "-x", "c", "-", "-o", least], input=source, text=True, check=True)
        for limit in LIMITS:
            for name, shape in SHAPES.items():
                try_sizes(program, check, limit, name, most_taken(least, shape, limit))


def try_sizes(program, check, limit, name, most_in_c):
    """Tries the program with up to as many bytes as a C program that does nothing takes."""
    shape = SHAPES[name]
    most = most_taken(program, shape, limit)
    where = f"in {name}, with {limit >> 10} KiB of stack"
    is_near = "near" if most_in_c - most <= LOADERS_BYTES else "less"
    check(f"at most {most} bytes, and {most_in_c} in C, {where}", (0, is_near, ""), 0, "near", "")
    for size in sorted({0, 1000, most // 2, most - 16, most - 1, most} & set(range(most + 1))):
        arguments, env = shape(size)
        right = 0, summed(arguments) + summed(list(env.values())), ""
        full = -signal.SIGTRAP, "", "ran out of stack"
        said = start_with(program, arguments, env, limit)
        # The small limits have no room for any program. 1 MiB has it for few bytes, and the largest for all.
        has_to_run = limit == 8 << 20 or (limit == 1 << 20 and size <= 1000)
        may_run = limit > 64 << 10 and said is not None and said[0] == 0
        check(f"{size} bytes {where}", said, *(right if has_to_run or may_run else full))


def address_space(process):
    """How much of it the process uses, in KiB."""
    return int(subprocess.check_output(["/bin/ps", "-o", "vsz=", "-p", str(process.pid)]))


def refused_threads(program):
    """How much more of the address space a thousand refused threads took, in KiB, and how the program ended."""
    process = subprocess.Popen([program, "refused"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    guard = threading.Timer(SECONDS, process.kill)
    guard.start()
    try:
        seen = []
        for word in ("full", "refused"):
            if process.stdout.readline() != word + "\n":
                return None
            seen.append(address_space(process))
            process.stdin.write("\n")
            process.stdin.flush()
        return seen[1] - seen[0], process.wait()
    finally:
        guard.cancel()
        process.kill()
        process.wait()


def main(program):
    program = os.path.abspath(program)
    os.chmod(program, 0o755)
    wrong = ran = 0

    def check(name, got, status, output, errors):
        nonlocal wrong, ran
        ran += 1
        good = got is not None and got[0] == status and got[1] == output and errors in got[2] and (errors or not got[2])
        wrong += not good
        print("ok   " if good else "WRONG", name, "" if good else str(got)[:300], flush=True)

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

    try_inputs(program, check)

    # A thread that macOS refuses gives its stack back. Kept ones would take many GiB together.
    ran += 1
    more = refused_threads(program)
    good = more is not None and more[0] < 1 << 20 and more[1] == 0
    wrong += not good
    print("ok   " if good else "WRONG", "refused threads, KiB more and status:", more, flush=True)

    print(f"{ran} starts, {wrong} wrong")
    sys.exit(bool(wrong) or not ran)


if __name__ == "__main__":
    main(*sys.argv[1:])
