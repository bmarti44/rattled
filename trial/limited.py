#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""limited.py SECONDS NAME COMMAND...: runs COMMAND, and says when it starts and ends. After SECONDS it says what the command's processes do,
ends them all, and the status is 124. Otherwise the status is the command's, or 128 and the signal."""
import os
import signal
import subprocess
import sys
import time


def look(pid):
    """Says what a process and its group do. It prints no environment."""
    for words in (["ps", "-o", "pid,stat,time,command", "-g", str(pid)], ["sample", str(pid), "1", "-mayDie"]):
        try:
            seen = subprocess.run(words, capture_output=True, text=True, timeout=30, errors="replace")
            print("\n".join(line[:200] for line in (seen.stdout + seen.stderr).splitlines()[:70]), flush=True)
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"{words[0]}: {type(error).__name__}", flush=True)


def run(seconds, name, words, **more):
    began = time.time()
    print(f"{time.strftime('%T')} STEP {name}: starts, {seconds:.0f} s at most", flush=True)
    started = subprocess.Popen(words, stdin=subprocess.DEVNULL, start_new_session=True, **more)
    try:
        status = started.wait(seconds)
        status = 128 - status if status < 0 else status
    except subprocess.TimeoutExpired:
        print(f"{time.strftime('%T')} STEP {name}: HANGS", flush=True)
        look(started.pid)
        try:
            os.killpg(started.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            started.kill()
        started.wait()
        status = 124
    print(f"{time.strftime('%T')} STEP {name}: ends with {status} after {time.time() - began:.1f} s", flush=True)
    return status


if __name__ == "__main__":
    sys.exit(run(float(sys.argv[1]), sys.argv[2], sys.argv[3:]))
