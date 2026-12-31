#!/usr/bin/env python3
"""Runs a command on Linux and says how much time, memory and disk each part of it took.

    tools/ci/measure.py NAME COMMAND ARGUMENT...

A line of output such as "Stage 3" starts a new part. Memory is what the whole machine uses, swap
included, and with each peak comes the process that had the most. It looks every 5 seconds and at the
end of each part, so a shorter peak can be missed. Disk is what is in use above the least so far. While
make-room still deletes, what the command writes stays partly hidden. It also keeps the largest proof of
the whole run, which may come while the machine has room. Last it says how long tasks of the whole machine
had to wait for the processors, the disk or memory, as the kernel counts it. It names the processor, since the same work
can take half as long again on another of GitHub's machines. The result goes to NAME.json
and, on GitHub, to the run's summary. costs-NAME.json.gz has what used the processors (ledger.py). If proof steps
say where their time went, times-NAME.log.gz has those lines (proof_ranking.py).

The command may use all but 1.5 GiB of the memory, and then swap. GitHub gives a machine up, with its
log and all results, if a command leaves GitHub's own agent too little to answer.
"""

import contextlib
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import ledger

LEFT_GIB = 1.5  # for GitHub's agent
EVERY = 5  # seconds between two samples
SAY_EVERY = 600  # seconds between two signs of life
PART = re.compile(r"^(Stage \d+|== .+)$")
# What a proof step says of its time, and Bazel's line before that. A log has none unless someone asked for it.
TIMES = re.compile(r"\b(?:rattle-time|antt-time|proof-family)-v1 |\bINFO: From (?:Checking|Taking|Running) the ")
PROOF = re.compile(r"\S*\brattle theorem ")  # not the sandbox that it runs in
LOOK_SHARE = 100  # after a look at all processes it waits this many times what that took, but not at a new peak


def memory_kib():
    with open("/proc/meminfo", encoding="ascii") as file:
        return {line.split(":")[0]: int(line.split()[1]) for line in file}


def used_gib():
    """Memory and swap in use on this machine."""
    kib = memory_kib()
    return (kib["MemTotal"] - kib["MemAvailable"] + kib["SwapTotal"] - kib["SwapFree"]) / 2**20


def processes(proc="/proc"):
    """What each process has in memory and swap, in GiB, and how it was called."""
    found = []
    for folder in Path(proc).glob("[0-9]*"):
        with contextlib.suppress(OSError):  # it has ended
            kib = re.findall(r"^(?:VmRSS|VmSwap):\s+(\d+)", (folder / "status").read_text(errors="replace"), re.MULTILINE)
            if kib:  # the kernel's own have none
                words = (folder / "cmdline").read_text(errors="replace").replace("\0", " ").replace("|", "/")
                found.append((sum(map(int, kib)) / 2**20, words.strip()))
    return found


def said(process):
    gib, words = process
    return f"{gib:.1f} GiB: {words[:200]}"


@contextlib.contextmanager
def fenced(name, command):
    """The command with a limit on its memory. sudo would give it another PATH."""
    limit = int(memory_kib()["MemTotal"] - LEFT_GIB * 2**20)
    scope = ["systemd-run", "--quiet", "--scope", f"--uid={os.getuid()}", f"--gid={os.getgid()}", f"--property=MemoryMax={limit}K"]
    # On the large machine AnTT's own tests and the model run alongside the tests that a merge waits for. Give those
    # tests twice the usual share when steps contend for a processor. Each can still take every free processor.
    unit = f"rattled-first-{os.getpid()}.scope" if name == "part-first" else None
    if unit:
        scope += [f"--unit={unit}", "--property=CPUWeight=200"]
    try:
        yield ["sudo", "--preserve-env", *scope, "env", f"PATH={os.environ['PATH']}", *command]
    finally:
        # The same Bazel serves the second part. It stays in this scope even after the first client leaves.
        if unit and not subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode:
            # It can also end between the two calls. Always report the command's own exit status and measurements.
            restored = subprocess.run(["sudo", "systemctl", "set-property", "--runtime", unit, "CPUWeight=100"])
            if restored.returncode:
                print(f"Could not restore the usual share for {unit}. Bazel may already have stopped", flush=True)


def processor(file="/proc/cpuinfo"):
    """What the kernel says of the first processor. ARM64 has no name there, only numbers, so then it's all but the long lists."""
    try:
        first = Path(file).read_text(encoding="utf-8", errors="replace").strip().partition("\n\n")[0]
    except OSError:
        first = ""
    says = {key.strip(): " ".join(value.split()) for key, _, value in (line.partition(":") for line in first.splitlines())}
    if says.get("model name"):
        more = {"cpu MHz": "{} MHz", "cache size": "{} cache"}
        return ", ".join([says["model name"], *(form.format(says[key]) for key, form in more.items() if says.get(key))])
    lists = ("processor", "flags", "Features", "bugs")
    return ", ".join(f"{key} {value}" for key, value in says.items() if value and key not in lists) or "unknown"


def disk_gib():
    return shutil.disk_usage(".").used / 2**30


def waited(folder="/proc/pressure"):
    """The seconds so far in which at least one task waited for each of these, and in which all did. Not every kernel says so."""
    found = {}
    for what in ("cpu", "io", "memory"):
        with contextlib.suppress(OSError):
            for how, micros in re.findall(r"^(some|full) .* total=(\d+)$", Path(folder, what).read_text(), re.MULTILINE):
                if (what, how) != ("cpu", "full"):  # the kernel doesn't count that for a whole machine, and says 0
                    found[f"{what}_{how}"] = int(micros) / 1e6
    return found


def shares(before, after, seconds):
    """In how many percent of the time tasks waited."""
    return {key: round(100 * (after[key] - before[key]) / seconds) for key in before.keys() & after.keys()}


class Meter:
    def __init__(self):
        self.least_disk = disk_gib()
        self.parts = []
        self.lock = threading.Lock()
        self.proof = (0.0, "")
        self.next_look = 0.0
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
            used = round(used_gib(), 1)
            if used > part["memory_gib"] or time.monotonic() >= self.next_look:
                began = time.thread_time()
                found = processes()
                self.next_look = time.monotonic() + LOOK_SHARE * (time.thread_time() - began)
                self.proof = max([self.proof, *(process for process in found if PROOF.match(process[1]))])
                if used > part["memory_gib"]:
                    part.update(memory_gib=used, largest=said(max(found, default=(0.0, ""))))
            disk = disk_gib()
            self.least_disk = min(self.least_disk, disk)
            part["disk_gib"] = max(part["disk_gib"], round(disk - self.least_disk, 1))
            part["minutes"] = round((time.monotonic() - self.began) / 60, 1)
            return dict(part)

    def watch(self, done):
        told = time.monotonic()
        while not done.wait(EVERY):
            part = self.sample()
            if time.monotonic() - told >= SAY_EVERY:
                told = time.monotonic()
                print(f"[measure] {part}", flush=True)


def keep(lines, file):
    try:
        with gzip.open(file, "wt", encoding="utf-8") as text:
            text.writelines(lines)
    except OSError as error:
        print(f"What the proof steps said of their time isn't kept: {error!r}")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    name, command, started, before = sys.argv[1], sys.argv[2:], time.monotonic(), waited()
    meter, done = Meter(), threading.Event()
    watcher = threading.Thread(target=meter.watch, args=(done,), daemon=True)
    watcher.start()
    kept, times = ledger.begin(name), []
    with fenced(name, command) as words:
        child = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for line in child.stdout:
            print(line, end="", flush=True)
            if TIMES.search(line):
                times.append(line)
            if PART.match(line.strip()):
                meter.start(line.strip().removeprefix("== "))
        status = child.wait()
    if kept:
        kept.finish(f"costs-{name}.json.gz")
    if any("-v1 " in line for line in times):
        keep(times, f"times-{name}.log.gz")
    done.set()
    watcher.join()
    meter.sample()

    parts, waits = meter.parts, shares(before, waited(), time.monotonic() - started)
    result = {
        "name": name,
        "exit_status": status,
        "processors": os.cpu_count(),
        "processor": processor(),
        "minutes": round((time.monotonic() - started) / 60, 1),
        "memory_gib": max(part["memory_gib"] for part in parts),
        "disk_gib": max(part["disk_gib"] for part in parts),
        "waited_percent": waits,
        "largest_proof": said(meter.proof) if meter.proof[1] else "",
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
            f"The first processor: {result['processor']}",
            "",
            "| Part | Minutes | Memory and swap, GiB | Disk, GiB | The largest process then |",
            "|---|---|---|---|---|",
            *rows,
            "",
            *(
                [f"In percent of the time, tasks waited: {', '.join(f'{it} {waits[it]}' for it in sorted(waits))}", ""]
                if waits
                else []
            ),
            *([f"The largest proof that a look found, at any time: {result['largest_proof']}", ""] if meter.proof[1] else []),
        ]
    )
    print(table)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(table + "\n")
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == "__main__":
    main()
