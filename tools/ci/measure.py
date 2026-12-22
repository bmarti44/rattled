#!/usr/bin/env python3
"""Runs a command on Linux and says how much time, memory and disk each part of it took.

    tools/ci/measure.py NAME COMMAND ARGUMENT...

A line of output such as "Stage 3" starts a new part. Memory is what the whole machine uses, swap
included, so it is an upper bound. The result goes to NAME.json and, on GitHub, to the run's summary.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

EVERY = 5  # seconds between two samples
SAY_EVERY = 600  # seconds between two signs of life
PART = re.compile(r"^(Stage \d+|== .+)$")


def used_gib():
    """Memory and swap in use on this machine."""
    with open("/proc/meminfo", encoding="ascii") as file:
        kib = {line.split(":")[0]: int(line.split()[1]) for line in file}
    memory = kib["MemTotal"] - kib["MemAvailable"]
    return (memory + kib["SwapTotal"] - kib["SwapFree"]) / 2**20


def disk_gib():
    return shutil.disk_usage(".").used / 2**30


class Meter:
    def __init__(self):
        self.disk_before = disk_gib()
        self.parts = []
        self.lock = threading.Lock()
        self.start("before the first part")

    def start(self, name):
        with self.lock:
            now = time.time()
            if self.parts:
                self.parts[-1]["minutes"] = round((now - self.began) / 60, 1)
            self.began = now
            self.parts.append({"part": name, "minutes": 0.0, "memory_gib": 0.0, "disk_gib": 0.0})

    def sample(self):
        with self.lock:
            part = self.parts[-1]
            part["memory_gib"] = max(part["memory_gib"], round(used_gib(), 1))
            part["disk_gib"] = max(part["disk_gib"], round(disk_gib() - self.disk_before, 1))
            part["minutes"] = round((time.time() - self.began) / 60, 1)
            return dict(part)

    def watch(self, done):
        said = time.time()
        while not done.wait(EVERY):
            part = self.sample()
            if time.time() - said >= SAY_EVERY:
                said = time.time()
                print(f"[measure] {part}", flush=True)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    name, command = sys.argv[1], sys.argv[2:]
    meter, done = Meter(), threading.Event()
    watcher = threading.Thread(target=meter.watch, args=(done,), daemon=True)
    watcher.start()
    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    for line in child.stdout:
        print(line, end="", flush=True)
        if PART.match(line.strip()):
            meter.start(line.strip().removeprefix("== "))
    status = child.wait()
    done.set()
    watcher.join()
    meter.sample()

    parts = [part for part in meter.parts if part["minutes"] or part["memory_gib"]]
    result = {
        "name": name,
        "exit_status": status,
        "processors": os.cpu_count(),
        "minutes": round(sum(part["minutes"] for part in parts), 1),
        "memory_gib": max((part["memory_gib"] for part in parts), default=0),
        "disk_gib": max((part["disk_gib"] for part in parts), default=0),
        "parts": parts,
    }
    with open(f"{name}.json", "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    rows = [f"| {p['part']} | {p['minutes']} | {p['memory_gib']} | {p['disk_gib']} |" for p in parts]
    rows.append(f"| **All** | {result['minutes']} | {result['memory_gib']} | {result['disk_gib']} |")
    table = "\n".join(
        [
            f"### {name}: exit status {status}, {result['processors']} processors",
            "",
            "| Part | Minutes | Memory and swap, GiB | Disk, GiB |",
            "|---|---|---|---|",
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
