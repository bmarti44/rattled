#!/usr/bin/env python3
"""Runs a command on Linux and says how much time, memory and disk each part of it took.

    tools/ci/measure.py NAME COMMAND ARGUMENT...

A line of output such as "Stage 3" starts a new part. Memory is what the whole machine uses, swap
included, and with each peak comes the process that had the most. It looks every 5 seconds and at the
end of each part, so a shorter peak can be missed. Disk is what is in use above the least so far. While
make-room still deletes, what the command writes stays partly hidden. The result goes to NAME.json and,
on GitHub, to the run's summary.

The command may use all but 1.5 GiB of the memory, and then swap. GitHub gives a machine up, with its
log and all results, if a command leaves GitHub's own agent too little to answer.
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

LEFT_GIB = 1.5  # for GitHub's agent
EVERY = 5  # seconds between two samples
SAY_EVERY = 600  # seconds between two signs of life
PART = re.compile(r"^(Stage \d+|== .+)$")


def memory_kib():
    with open("/proc/meminfo", encoding="ascii") as file:
        return {line.split(":")[0]: int(line.split()[1]) for line in file}


def used_gib():
    """Memory and swap in use on this machine."""
    kib = memory_kib()
    return (kib["MemTotal"] - kib["MemAvailable"] + kib["SwapTotal"] - kib["SwapFree"]) / 2**20


def largest(proc="/proc"):
    """What the process with the most memory and swap has, and how it was called."""
    found = [(0.0, "")]
    for folder in Path(proc).glob("[0-9]*"):
        with contextlib.suppress(OSError):  # it has ended
            kib = re.findall(r"^(?:VmRSS|VmSwap):\s+(\d+)", (folder / "status").read_text(errors="replace"), re.MULTILINE)
            words = (folder / "cmdline").read_text(errors="replace").replace("\0", " ").replace("|", "/")
            found.append((sum(map(int, kib)) / 2**20, words.strip()))
    gib, words = max(found)
    return f"{gib:.1f} GiB: {words[:200]}"


def fenced(command):
    """The command with a limit on its memory. sudo would give it another PATH."""
    limit = int(memory_kib()["MemTotal"] - LEFT_GIB * 2**20)
    scope = ["systemd-run", "--quiet", "--scope", f"--uid={os.getuid()}", f"--gid={os.getgid()}", f"--property=MemoryMax={limit}K"]
    return ["sudo", "--preserve-env", *scope, "env", f"PATH={os.environ['PATH']}", *command]


def disk_gib():
    return shutil.disk_usage(".").used / 2**30


class Meter:
    def __init__(self):
        self.least_disk = disk_gib()
        self.parts = []
        self.lock = threading.Lock()
        self.start("before the first part")

    def start(self, name):
        if self.parts:
            self.sample()
        with self.lock:
            self.began = time.monotonic()
            self.parts.append({"part": name, "minutes": 0.0, "memory_gib": 0.0, "disk_gib": 0.0, "largest": ""})

    def sample(self):
        with self.lock:
            part = self.parts[-1]
            if (used := round(used_gib(), 1)) > part["memory_gib"]:
                part.update(memory_gib=used, largest=largest())
            disk = disk_gib()
            self.least_disk = min(self.least_disk, disk)
            part["disk_gib"] = max(part["disk_gib"], round(disk - self.least_disk, 1))
            part["minutes"] = round((time.monotonic() - self.began) / 60, 1)
            return dict(part)

    def watch(self, done):
        said = time.monotonic()
        while not done.wait(EVERY):
            part = self.sample()
            if time.monotonic() - said >= SAY_EVERY:
                said = time.monotonic()
                print(f"[measure] {part}", flush=True)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    name, command, started = sys.argv[1], sys.argv[2:], time.monotonic()
    meter, done = Meter(), threading.Event()
    watcher = threading.Thread(target=meter.watch, args=(done,), daemon=True)
    watcher.start()
    child = subprocess.Popen(fenced(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for line in child.stdout:
        print(line, end="", flush=True)
        if PART.match(line.strip()):
            meter.start(line.strip().removeprefix("== "))
    status = child.wait()
    done.set()
    watcher.join()
    meter.sample()

    parts = meter.parts
    result = {
        "name": name,
        "exit_status": status,
        "processors": os.cpu_count(),
        "minutes": round((time.monotonic() - started) / 60, 1),
        "memory_gib": max(part["memory_gib"] for part in parts),
        "disk_gib": max(part["disk_gib"] for part in parts),
        "parts": parts,
    }
    with open(f"{name}.json", "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    rows = [f"| {p['part']} | {p['minutes']} | {p['memory_gib']} | {p['disk_gib']} | {p['largest']} |" for p in parts]
    rows.append(f"| **All** | {result['minutes']} | {result['memory_gib']} | {result['disk_gib']} | |")
    table = "\n".join(
        [
            f"### {name}: exit status {status}, {result['processors']} processors",
            "",
            "| Part | Minutes | Memory and swap, GiB | Disk, GiB | The largest process then |",
            "|---|---|---|---|---|",
            *rows,
            "",
        ]
    )
    print(table)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(table + "\n")
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == "__main__":
    main()
