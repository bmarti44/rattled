#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Says every 20 seconds how a machine of GitHub's is doing, for a job that lost its machine twice.

    beat.py FILE NAME < TOKEN

It runs beside the job's steps, in the control group of GitHub's agent, and writes its lines to FILE until FILE.stop exists.
GitHub seldom keeps the log of a lost machine. So it also writes them once a minute to a check run on the commit, called NAME,
unless TOKEN is empty. A line has:

- the memory that is free, swap in use, what went in and out of swap, and page faults that had to read from the disk;
- how long tasks waited for memory, disk and processor since the last line, in percent. The first number is for at least one
  task, the second for all of them. First comes the whole machine, then the agent's control group;
- how late a process woke that sleeps for one second at a time, at worst. The agent needs its turn just so to keep its connection;
- how long a connection to github.com took to open, what GitHub's own processes have in memory and in swap, the disk, the load,
  the time that the host took from this machine, and the five largest processes. A star marks one in the agent's control group.

Other lines say in which control group Bazel's server is and what limit of memory holds there, and what the kernel warns of.
Only a process's program, its step and its crate are named, never its command line.
"""

import contextlib
import json
import multiprocessing
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("BEAT_ROOT", "/"))  # a rehearsal has its own /proc and /sys
PROC, GROUPS = ROOT / "proc", ROOT / "sys/fs/cgroup"
API = os.environ.get("BEAT_API", "https://api.github.com")
EVERY = float(os.environ.get("BEAT_EVERY", "20"))  # seconds between two lines
SENT_EVERY = 3  # lines
IN_A_CHECK = 90  # beats. One check run has room for 65,535 characters
LONGEST = 600  # characters in a line, and a third of it in one of the kernel's
AT_MOST = 200 * 60  # seconds
GITHUBS = re.compile(r"Runner\.(Listener|Worker)|hosted-compute-agent|provjobd")
PAGE_MIB = 4 / 1024


def text(path):
    with contextlib.suppress(OSError):
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def numbers(path):
    """The first number of each line by the word before it, as in /proc/meminfo and /proc/vmstat."""
    return {name: int(value) for name, value in re.findall(r"^(\w+):?\s+(\d+)", text(path), re.MULTILINE)}


def gib(kib):
    return kib / 2**20


def group_of(process):
    """The control group of a process, as a path from the root of all."""
    lines = text(PROC / str(process) / "cgroup").splitlines()
    return next((line[3:] for line in lines if line.startswith("0::")), "")


def limits(group):
    """Each limit of memory that holds for a control group, its own or that of one above it."""
    found, at = [], group
    while at not in ("", "/"):
        for name in ("memory.max", "memory.high", "memory.swap.max"):
            value = text(GROUPS / at.lstrip("/") / name).strip()
            if value.isdigit():
                found.append(f"{name} {int(value) / 2**30:.1f} GiB at {at}")
        at = os.path.dirname(at)
    return "; ".join(found) or "no limit of memory"


def held(group):
    value = text(GROUPS / group.lstrip("/") / "memory.current").strip()
    return f"{int(value) / 2**30:.1f}" if value.isdigit() else "-"


def waited(folder, suffix):
    """The seconds so far in which tasks waited, or nothing if the kernel doesn't say."""
    found = {}
    for what in ("memory", "io", "cpu"):
        lines = text(folder / f"{what}{suffix}")
        for how, micros in re.findall(r"^(some|full) .*total=(\d+)$", lines, re.MULTILINE):
            found[what, how] = int(micros) / 1e6
    return found


def shares(before, after, seconds):
    def one(*key):
        return f"{100 * (after[key] - before[key]) / seconds:.0f}" if key in before and key in after else "-"

    memory, disk = (f"{one(what, 'some')}/{one(what, 'full')}" for what in ("memory", "io"))
    return f"memory {memory}, disk {disk}, processor {one('cpu', 'some')}"


def short(words):
    """What tells a process apart, without a path or anything else that it was given."""
    program = os.path.basename((words[0].split() or ["?"])[0]) if words else "?"
    crate = words[words.index("--crate-name") + 1] if "--crate-name" in words[:-1] else ""
    step = words[1] if program == "rattle" and len(words) > 1 and words[1].isalpha() else ""
    return " ".join(re.sub(r"[^\w.()+-]", "", it)[:40] for it in (program, step, crate) if it)


def processes():
    """The number, memory, swap, slow page faults and words of each process. The kernel's own have no memory."""
    found = []
    for folder in PROC.glob("[0-9]*"):
        kib = dict(re.findall(r"^(VmRSS|VmSwap):\s+(\d+)", text(folder / "status"), re.MULTILINE))
        if "VmRSS" in kib:
            fields = text(folder / "stat").rpartition(") ")[2].split()
            faults = int(fields[9]) if len(fields) > 9 else 0
            words = text(folder / "cmdline").split("\0")
            found.append((int(folder.name), gib(int(kib["VmRSS"])), gib(int(kib.get("VmSwap", 0))), faults, words))
    return found


def sleeper(late, woke):
    """Runs in a process of its own, so that nothing else in here can hold it up."""
    while True:
        began = time.monotonic()
        time.sleep(1)
        woke.value = time.monotonic()
        with late.get_lock():
            late.value = max(late.value, woke.value - began - 1)


class Connection:
    """Opens one connection for each line, and never keeps the line waiting."""

    def __init__(self):
        self.said, self.thread = "-", None

    def next(self):
        if self.thread and self.thread.is_alive():
            return "still waits"
        said, self.thread = self.said, threading.Thread(target=self.open, daemon=True)
        self.thread.start()
        return said

    def open(self):
        began = time.monotonic()
        try:
            socket.create_connection(("github.com", 443), timeout=30).close()
            self.said = f"{1000 * (time.monotonic() - began):.0f} ms"
        except OSError as error:
            self.said = f"failed after {time.monotonic() - began:.0f} s ({type(error).__name__})"


class Kernel:
    """What the kernel warns of from now on."""

    def __init__(self):
        self.lines, self.lock = [], threading.Lock()
        command = ["sudo", "--non-interactive", "dmesg", "--follow-new", "--level=emerg,alert,crit,err,warn"]
        with contextlib.suppress(OSError):
            pipes = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
            child = subprocess.Popen(command, text=True, errors="replace", **pipes)
            threading.Thread(target=self.read, args=(child,), daemon=True).start()

    def read(self, child):
        for line in child.stdout:
            with self.lock:
                self.lines.append(line.strip()[: LONGEST // 3])

    def next(self):
        with self.lock:
            found, self.lines = self.lines, []
        return found[:8] + ([f"and {len(found) - 8} more"] if len(found) > 8 else [])


class Sheet:
    """One check run: its lines, its number at GitHub, whether more lines come, and whether GitHub has them all."""

    def __init__(self, title):
        self.title, self.lines, self.id, self.is_full, self.is_done = title, [], None, False, False


class Check:
    """The same lines in check runs on the commit, which outlive the machine. A slow answer or none never holds up a line."""

    def __init__(self, name, token):
        self.name, self.token, self.wrong, self.wake = name, token, "", threading.Event()
        self.place = f"{API}/repos/{os.environ.get('GITHUB_REPOSITORY', '')}/check-runs"
        self.sheets = [Sheet(f"{name}, sheet 1")]
        threading.Thread(target=self.run, daemon=True).start()

    def turn(self):
        self.sheets[-1].is_full = True
        self.sheets.append(Sheet(f"{self.name}, sheet {len(self.sheets) + 1}"))

    def run(self):
        while self.wake.wait():
            self.wake.clear()
            for sheet in list(self.sheets):
                if self.token and sheet.lines and not sheet.is_done:
                    self.send(sheet)

    def send(self, sheet):
        """If this fails, the next minute tries again with all of the sheet's lines."""
        is_full, lines = sheet.is_full, "\n".join(sheet.lines)[-65000:]
        body = {"output": {"title": sheet.title, "summary": "trial/beat.py explains the lines.", "text": f"```\n{lines}\n```"}}
        body |= {"status": "completed", "conclusion": "neutral"} if is_full else {"status": "in_progress"}
        if not sheet.id:
            body |= {"name": sheet.title, "head_sha": os.environ.get("GITHUB_SHA", "")}
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "trial",
        }
        place, method = (f"{self.place}/{sheet.id}", "PATCH") if sheet.id else (self.place, "POST")
        request = urllib.request.Request(place, json.dumps(body).encode(), headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as answer:
                sheet.id = sheet.id or int(json.load(answer)["id"])
            sheet.is_done = is_full
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.wrong = f"a check run was not written: {type(error).__name__} {getattr(error, 'code', '')}".strip()

    def finish(self):
        self.sheets[-1].is_full = True
        self.wake.set()
        until = time.monotonic() + 40
        while self.token and time.monotonic() < until and not all(sheet.is_done or not sheet.lines for sheet in self.sheets):
            time.sleep(0.2)


class Beat:
    def __init__(self, file, name, token):
        fork = multiprocessing.get_context("fork")
        self.late, self.woke = fork.Value("d", 0.0), fork.Value("d", time.monotonic())
        fork.Process(target=sleeper, args=(self.late, self.woke), daemon=True).start()
        self.file, self.began, self.check = file, time.monotonic(), Check(name, token)
        self.kernel, self.connection = Kernel(), Connection()
        self.own, self.server, self.count = group_of(os.getpid()), None, 0
        self.before = self.state()
        size = gib(numbers(PROC / "meminfo").get("MemTotal", 0))
        self.say(f"[beat] {name}: {size:.2f} GiB of memory, {os.cpu_count()} processors, a line every {EVERY:.0f} s")
        self.say(f"[beat] this program is in {self.own or '?'}: {limits(self.own)}")
        for number, _, _, _, words in processes():
            if GITHUBS.search(" ".join(words)):
                self.say(f"[beat] GitHub's {short(words)} is in {group_of(number) or '?'}")

    def say(self, line):
        with open(self.file, "a", encoding="utf-8") as file:
            file.write(line[:LONGEST] + "\n")
        self.check.sheets[-1].lines.append(line[:LONGEST])

    def state(self):
        ticks = [int(it) for it in text(PROC / "stat").partition("\n")[0].split()[1:9]]
        return {
            "at": time.monotonic(),
            "pages": numbers(PROC / "vmstat"),
            "machine": waited(PROC / "pressure", ""),
            "agent": waited(GROUPS / self.own.lstrip("/"), ".pressure"),
            "taken": ticks[7] if len(ticks) == 8 else 0,
            "ticks": sum(ticks),
        }

    def line(self):
        before, now = self.before, self.state()
        self.before, seconds = now, max(now["at"] - before["at"], 0.001)

        def rate(name):
            return (now["pages"].get(name, 0) - before["pages"].get(name, 0)) / seconds

        with self.late.get_lock():
            late, self.late.value = self.late.value, 0.0
        late = max(late, time.monotonic() - self.woke.value - 1)  # it may still wait for its turn
        memory, found, disk = numbers(PROC / "meminfo"), processes(), shutil.disk_usage(ROOT)
        for number, _, _, _, words in found:
            if words[0].startswith("bazel(") and (number, group_of(number)) != self.server:
                self.server = number, group_of(number)
                self.say(f"[server] Bazel's, process {number}, is in {self.server[1] or '?'}: {limits(self.server[1])}")
        githubs = [it for it in found if GITHUBS.search(" ".join(it[4]))]
        largest = sorted(found, key=lambda it: it[1] + it[2], reverse=True)[:5]
        named = [f"{it[1] + it[2]:.1f} {short(it[4])}{'*' if group_of(it[0]) == self.own else ''}" for it in largest]
        swap = gib(memory.get("SwapTotal", 0) - memory.get("SwapFree", 0))
        moved = f"in {rate('pswpin') * PAGE_MIB:.1f} out {rate('pswpout') * PAGE_MIB:.1f} MiB/s"
        taken = 100 * (now["taken"] - before["taken"]) / max(now["ticks"] - before["ticks"], 1)
        parts = [
            f"[beat] {time.strftime('%H:%M:%S', time.gmtime())} {(now['at'] - self.began) / 60:.1f} min",
            f"free {gib(memory.get('MemAvailable', 0)):.1f} GiB, swap {swap:.1f}, {moved}, {rate('pgmajfault'):.0f} faults/s",
            f"waited % {shares(before['machine'], now['machine'], seconds)}",
            f"agent's group {shares(before['agent'], now['agent'], seconds)}, {held(self.own)} GiB with files",
            f"woke late by {1000 * late:.0f} ms",
            f"github.com {self.connection.next()}",
            f"GitHub's own {sum(it[1] for it in githubs):.2f} GiB, in swap {sum(it[2] for it in githubs):.2f}",
            f"disk {disk.used / 2**30:.1f} used {disk.free / 2**30:.1f} free",
            f"load {text(PROC / 'loadavg').partition(' ')[0]}, host took {taken:.0f}%",
            ", ".join(named),
        ]
        self.say(" | ".join(parts))
        for line in self.kernel.next():
            self.say(f"[kernel] {line}")
        self.count += 1

    def watch(self):
        stop = Path(f"{self.file}.stop")
        while not stop.exists() and time.monotonic() - self.began < AT_MOST:
            until = time.monotonic() + EVERY
            while (left := until - time.monotonic()) > 0 and not stop.exists():
                time.sleep(min(left, 1))
            self.line()
            if self.count % SENT_EVERY == 0:
                if self.check.wrong:
                    self.say(f"[beat] {self.check.wrong}")
                    self.check.wrong = ""
                if self.count % IN_A_CHECK == 0:
                    self.check.turn()
                self.check.wake.set()
        self.say("[beat] ended")
        self.check.finish()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    Beat(sys.argv[1], sys.argv[2], sys.stdin.read().strip()).watch()
