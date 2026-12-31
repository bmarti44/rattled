#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Repeats one step of the compiler, each time from nothing and with three threads, and says how each run ended.

It stops after GOOD good runs, after SECONDS, or after three crashes. A run that lasts LIMIT seconds is ended, and is "cut". The last
line has the counts. The exit status is 0 only if at least LEAST runs were good and none crashed, failed or was lost.

STEP has the step's words, each with a zero behind it but the last. With --bazel the words are a command that has Bazel run the step,
and REMOVED is what it has to make again. --beside repeats another step at the same time. Its end isn't counted, but a crash of it is
kept too. --keep loads a library into the step that writes its memory and registers to a file if it crashes. The step then starts
PROGRAM itself, since Bazel's is a shell script, and macOS's shell passes no such library on. --watched runs the step under lldb,
which says where a crash was and keeps the process's memory.
Each process gets only PATH and HOME, so nothing of the job's environment is in what this keeps."""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

asked = argparse.ArgumentParser()
asked.add_argument("step")
asked.add_argument("folder", help="where the step runs")
asked.add_argument("out")
for name in ("good", "least", "seconds", "limit"):
    asked.add_argument(f"--{name}", type=float, required=True)
asked.add_argument("--bazel", metavar="REMOVED")
asked.add_argument("--beside", metavar="STEP")
asked.add_argument("--watched", action="store_true")
asked.add_argument("--keep", nargs=2, metavar=("LIBRARY", "PROGRAM"))
asked = asked.parse_args()
out, end, here = Path(asked.out).resolve(), time.time() + asked.seconds, Path(__file__).resolve().parent
env = {"PATH": os.environ["PATH"] if asked.bazel else "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": os.environ["HOME"]}
if not asked.bazel:
    env["RATTLED_PROOF_TIMES"] = "1"
lock, ends, stopping = threading.Lock(), [], threading.Event()
BY_SIGNAL = re.compile(rb" failed: \((?!Exit)[^)]*\)")  # Bazel's words for a step that a signal ended


def words_of(file, folder):
    words = [it.decode() for it in Path(file).read_bytes().split(b"\0")]
    if asked.bazel and folder.name != "beside":
        return words
    output = folder / Path(words[words.index("--output") + 1]).name
    (folder / f"{output.name}.cache").mkdir(parents=True)
    words[words.index("--output") + 1], words[words.index("--threads") + 1] = str(output), "3"
    return words


def under_lldb(words, folder):
    """`-k` is what lldb does if the program crashes."""
    options = [word for it in (f"command script import {here / 'crash.py'}", f"crash {folder / 'core'}") for word in ("-k", it)]
    return ["lldb", "--batch", "--no-lldbinit", "-o", "settings set target.disable-aslr false", "-o", "process launch",
            *options, "--", *words]


def stop(started, folder):
    """Ends it and what it started. A process that has just ended, but isn't waited for yet, refuses a signal on macOS."""
    for it in (lambda: os.killpg(started.pid, signal.SIGKILL), started.kill):
        try:
            it()
        except (ProcessLookupError, PermissionError):
            pass
    subprocess.run(["pkill", "-KILL", "-f", f"{folder}/"], check=False)  # lldb gives the step a group of its own
    return started.wait()


def run(file, name, number, is_beside=False):
    """How it ended: good, crashed, failed or cut. What isn't good or cut is kept."""
    folder = out / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    log, words, watched = folder / "log", words_of(file, folder), asked.watched and not is_beside
    if asked.bazel and not is_beside:
        for it in Path(asked.bazel).parent.glob(Path(asked.bazel).name + "*"):
            subprocess.run(["chmod", "-R", "u+w", it], check=True)
            shutil.rmtree(it) if it.is_dir() else it.unlink()
    began = time.time()
    is_cut = False
    own = env | {"DYLD_INSERT_LIBRARIES": asked.keep[0], "KEEP_AT": str(folder / "core")} if asked.keep and not is_beside else env
    if asked.keep and not is_beside:
        words[0] = asked.keep[1]
    with open(log, "wb") as file:
        started = subprocess.Popen(under_lldb(words, folder) if watched else words, cwd=asked.folder, env=own,
                                   stdin=subprocess.DEVNULL, stdout=file, stderr=file, start_new_session=True)
        while (status := started.poll()) is None:
            time.sleep(0.2)
            lasted = time.time() - began
            if watched and lasted > asked.limit and b"CRASH" in log.read_bytes() and lasted < asked.limit + 900:
                continue  # it's writing the memory
            if is_beside and stopping.is_set() or not is_beside and lasted > asked.limit:
                is_cut, status = True, stop(started, folder)
                break
    text = log.read_bytes()
    if b"CRASH" in text if watched else BY_SIGNAL.search(text) if asked.bazel and not is_beside else status < 0 and not is_cut:
        said = "crashed"
    elif is_cut:
        said = "cut"
    elif watched:
        said = "good" if b"exited with status = 0" in text else "failed"
    elif asked.bazel and not is_beside:
        did_run = Path(asked.bazel).is_file() and re.search(rb" [1-9][0-9]* darwin-sandbox", text)
        said = "good" if status == 0 and did_run else "failed"
    else:
        said = "good" if status == 0 else "failed"
    phases = [f"{it.split()[2].decode().rpartition('.')[2]} {int(it.split()[3]) / 1e6:.1f}" for it in text.splitlines()
              if re.match(rb"rattle-time-v1 \S+ \S+ [0-9]+$", it)]
    print(f"{time.strftime('%T')} {name} {number}: {said} ({status}) after {time.time() - began:.1f} s; {', '.join(phases)}", flush=True)
    if said in ("crashed", "failed"):
        kept = out / f"{said}-{name}-{number}"
        kept.mkdir()
        for it in (log, folder / "core"):
            if it.exists():
                shutil.move(it, kept / it.name)
        print(text[-60000:].decode(errors="replace"), flush=True)
    return said


def beside():
    number = 0
    while not stopping.is_set():
        number += 1
        try:
            said = run(asked.beside, "beside", number, is_beside=True)
        except Exception:
            traceback.print_exc()
            said = "lost"
        with lock:
            ends.append(f"beside {said}")
        if said not in ("good", "crashed", "cut"):
            return


other = threading.Thread(target=beside) if asked.beside else None
if other:
    other.start()
number = 0
while time.time() < end and ends.count("good") < asked.good and ends.count("crashed") < 3 and ends.count("lost") + ends.count("failed") < 3:
    number += 1
    try:
        said = run(asked.step, "step", number)
    except Exception:
        traceback.print_exc()
        said = "lost"
    with lock:
        ends.append(said)
stopping.set()
if other:
    other.join()
count = {it: ends.count(it) for it in ("good", "crashed", "failed", "cut", "lost")}
bad = count["crashed"] + count["failed"] + count["lost"] + sum(ends.count(f"beside {it}") for it in ("crashed", "failed", "lost"))
enough = count["good"] >= asked.least
line = ", ".join(f"{number} {it}" for it, number in count.items())
if asked.beside:
    line += "; beside it: " + (", ".join(f"{ends.count(it)} {it[7:]}" for it in sorted(set(ends)) if it.startswith("beside")) or "none")
print(f"RESULT {'green' if enough and not bad else 'RED'}: {line}; at least {asked.least:.0f} good runs were asked for", flush=True)
sys.exit(0 if enough and not bad else 1)
