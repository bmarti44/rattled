#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""repeat.py ARGS EXECROOT OUT SECONDS LIMIT COPIES [--watched]

Repeats one step of the compiler until SECONDS are over, COPIES at a time, each from nothing and with three threads. A run that
lasts LIMIT seconds is ended. Prints how each run ended. ARGS has the step's words, each with a zero behind it.
--watched runs each under lldb, which says where a crash was and keeps the process's memory. Ends after three crashes.
Each process gets only PATH and HOME, so nothing of the job's environment is in what this keeps."""
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

args, root, out, seconds, limit, copies = sys.argv[1:7]
watched = "--watched" in sys.argv
words = [it.decode() for it in Path(args).read_bytes().split(b"\0")]
out, end, limit = Path(out).resolve(), time.time() + float(seconds), float(limit)
here = Path(__file__).resolve().parent
env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": os.environ["HOME"], "RATTLED_PROOF_TIMES": "1"}
lock, runs, crashes = threading.Lock(), [], []


def step(folder):
    mine = list(words)
    mine[mine.index("--output") + 1] = str(folder / "std.contracts")
    mine[mine.index("--threads") + 1] = "3"
    return mine


def under_lldb(command, folder):
    """`-k` is what lldb does if the program crashes."""
    on_crash = [f"command script import {here / 'crash.py'}", f"crash {folder / 'core'}"]
    options = [word for it in on_crash for word in ("-k", it)]
    return ["lldb", "--batch", "--no-lldbinit", "-o", "settings set target.disable-aslr false", "-o", "process launch",
            *options, "--", *command]


def run(copy, number):
    folder = out / f"copy{copy}"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "std.contracts.cache").mkdir(parents=True)
    log, command = folder / "log", step(folder)
    began = time.time()
    with open(log, "wb") as file:
        started = subprocess.Popen(under_lldb(command, folder) if watched else command, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                   stdout=file, stderr=file, start_new_session=True)
        is_cut = False
        try:
            status = started.wait(limit)
        except subprocess.TimeoutExpired:
            if watched and b"CRASH" in log.read_bytes():
                status = started.wait(900)  # it's writing the memory
            else:
                is_cut = True
                subprocess.run(["pkill", "-KILL", "-f", f"{folder}/std.contracts"], check=False)
                os.killpg(started.pid, signal.SIGKILL)
                status = started.wait()
    text = log.read_bytes()
    crashed = b"CRASH" in text if watched else status < 0 and not is_cut
    said = "cut" if is_cut and not crashed else "CRASHED" if crashed else f"ended {status}"
    phase = [it.split()[2].decode() for it in text.splitlines() if it.startswith(b"rattle-time-v1 std ")]
    with lock:
        runs.append(said)
        print(f"{time.strftime('%T')} copy {copy} run {number}: {said} {status} after {time.time() - began:.1f} s, "
              f"last finished phase {phase[-1] if phase else 'none'}", flush=True)
        if crashed or (not is_cut and status != 0):
            kept = out / f"crash-{copy}-{number}"
            kept.mkdir()
            for it in (log, folder / "core"):
                if it.exists():
                    shutil.move(it, kept / it.name)
            print(text[-60000:].decode(errors="replace"), flush=True)
        if crashed:
            crashes.append(number)


def repeat(copy):
    number = 0
    while time.time() < end and len(crashes) < 3:
        number += 1
        run(copy, number)


threads = [threading.Thread(target=repeat, args=(copy,)) for copy in range(int(copies))]
for it in threads:
    it.start()
for it in threads:
    it.join()
print(f"{len(runs)} runs, {len(crashes)} crashed, {runs.count('cut')} cut at {limit:.0f} s")
