#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Whole-machine samples for one disposable Linux runner. Start after checkout and stop before keeping the results.

Run perf only with the access the runner already has. The pipe carries instruction addresses and frame-pointer chains,
never stack contents. No recording, arguments, paths or addresses go in the artifact. If perf is missing or refused,
keep the machine counters and each live program's change in ticks, with the function explicitly unknown.
"""

import contextlib
import gzip
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

RATE = 23
# perf script -F comm,pid,time,ip,sym. One header followed by innermost frame first.
HEADER = re.compile(r"^\s*(.*?)\s+(\d+)\s+(\d+\.\d+):\s*(.*)$")
FRAME = re.compile(r"^\s*[0-9a-f]+\s+(.+?)\s*$")
PROGRAM = re.compile(r"[\w.()+-]{1,40}")
UNKNOWN = "[unknown]"
LIMIT = 75_000  # different frames per job
MAX_ROWS = 600_000


def program(name):
    return name if PROGRAM.fullmatch(name) else "other"


def symbol(text):
    name = re.sub(r"\+0x[0-9a-f]+$|::h[0-9a-f]{16}$|\[[0-9a-f]{16}\]", "", text)
    if "/" in name or re.fullmatch(r"(?:0x)?[0-9a-f]{6,}", name):
        return UNKNOWN
    return re.sub(r"[^\w.:<>,()\[\] +*~$-]", "?", name[:200]) or UNKNOWN


def stacks(lines):
    """Consume perf output as it arrives. Only the leaf and its nearest distinct caller are kept."""
    header, frames = None, []
    for line in lines:
        if match := HEADER.match(line):
            if header and frames:
                yield (*header, *frames[:1], frames[1] if len(frames) > 1 else "")
            name, number, stamp, line = match.groups()
            header, frames = (float(stamp), int(number), program(name)), []
        if header and len(frames) < 2 and (frame := FRAME.match(line)) and (not frames or frame[1] != frames[0]):
            frames.append(frame[1])
    if header and frames:
        yield (*header, *frames[:1], frames[1] if len(frames) > 1 else "")


def plain(names):
    """Rust v0 names can survive perf's demangler. Use binutils once per job, before shortening names."""
    found = [name for name in names if name.startswith(("_R", "_ZN"))]
    changed = {}
    if found:
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            done = subprocess.run(
                ["c++filt"], input="\n".join(found) + "\n", capture_output=True, text=True, errors="replace", timeout=8
            )
            if not done.returncode and len(lines := done.stdout.splitlines()) == len(found):
                changed = dict(zip(found, lines))
    return [symbol(changed.get(name, name)) if name else "" for name in names]


def cpu(proc):
    with (proc / "stat").open("rb") as file:
        user, nice, system, idle, disk, irq, soft, stolen = map(int, file.readline().split()[1:9])
    return user + nice + system + irq + soft, idle, disk, stolen, system


def counts(proc):
    """Stall seconds overlap one another. A fault is an event, not a duration."""
    found = {}
    for kind in ("memory", "io", "cpu"):
        with contextlib.suppress(OSError):
            text = (proc / "pressure" / kind).read_text()
            for part, micros in re.findall(r"^(some|full) .* total=(\d+)$", text, re.MULTILINE):
                found[kind + "_" + part] = int(micros) / 1e6
    for file, fields in (("stat", "processes"), ("vmstat", "pgfault|pgmajfault|pswpin|pswpout")):
        with contextlib.suppress(OSError):
            for name, value in re.findall(rf"^({fields}) (\d+)$", (proc / file).read_text(), re.MULTILINE):
                found[name] = int(value)
    return found


def ticks(proc):
    """Use the process's ticks, not also those of its children. A reused number starts a new interval."""
    found = {}
    for number in filter(str.isdigit, os.listdir(proc)):
        with contextlib.suppress(OSError, ValueError, IndexError):
            head, _, tail = (proc / number / "stat").read_bytes().rpartition(b")")
            fields = tail.split()
            key = int(number), int(fields[19])
            name = program(head.partition(b"(")[2].decode(errors="replace"))
            found[key] = name, int(fields[11]) + int(fields[12])
    return found


def sleeping(proc, number, waits):
    """Only active programs' threads. Report observations, not a time or a cause of CPU idleness."""
    tasks = proc / str(number) / "task"
    with contextlib.suppress(OSError):
        for tid in os.listdir(tasks)[:32]:
            with contextlib.suppress(OSError):
                where = (tasks / tid / "wchan").read_text().strip()
                if "futex" in where:
                    waits["futex"] += 1
                elif where and where != "0":
                    waits["other"] += 1
                else:
                    waits["running or hidden"] += 1


class Recorder:
    def __init__(self, opened=None):
        self.opened = opened
        self.names = {"": 0, UNKNOWN: 1}
        self.rows = Counter()
        self.recorder = self.reader = self.thread = None
        self.status = "perf missing"
        self.dropped = 0

    def start(self):
        perf = shutil.which("perf")
        if not perf:
            return
        self.status = "perf unavailable"
        record = [
            perf,
            "record",
            "-q",
            "-a",
            "-F",
            str(RATE),
            "-e",
            "cpu-clock",
            "--clockid",
            "monotonic",
            "--call-graph",
            "fp",
            "--no-buildid",
            "-m",
            "512K",
            "-o",
            "-",
        ]
        script = [perf, "script", "-i", "-", "--no-inline", "-F", "comm,pid,time,ip,sym"]
        self.recorder = subprocess.Popen(record, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.reader = subprocess.Popen(
            script, stdin=self.recorder.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace"
        )
        self.recorder.stdout.close()
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        def index(name):
            if len(name) > 2048 or len(self.names) >= LIMIT:
                return self.names.get(name, 1)
            return self.names.setdefault(name, len(self.names))

        for at, pid, comm, leaf, caller in stacks(self.reader.stdout):
            if self.opened is not None:
                with contextlib.suppress(OSError):
                    self.opened.touch()
                self.opened = None
            if not pid:  # Idle is measured directly in /proc/stat.
                continue
            if len(self.rows) < MAX_ROWS:
                self.rows[round(at, 2), pid, comm, index(leaf), index(caller)] += 1
            else:
                self.dropped += 1

    def stop(self):
        if self.recorder and self.recorder.poll() is None:
            self.recorder.send_signal(signal.SIGINT)
        for process in (self.recorder, self.reader):
            if process:
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if self.thread:
            self.thread.join()
            self.reader.stdout.close()
            if self.rows:
                self.status = "perf" if not self.reader.returncode and not self.recorder.returncode else "partial perf"
            else:
                self.status = f"no perf samples ({self.recorder.returncode}, {self.reader.returncode})"


def spent():
    return sum(
        it.ru_utime + it.ru_stime for it in (resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    )


def watch(stop, output, proc=Path("/proc")):
    began, offset, hz = time.monotonic(), time.time() - time.monotonic(), os.sysconf("SC_CLK_TCK")
    before, last, previous = counts(proc), cpu(proc), ticks(proc)
    series, fallback, waits, active = [], Counter(), Counter(), Counter()
    recorder = Recorder(stop.parent / "opened")
    with contextlib.suppress(OSError):
        recorder.start()
    looks, recent = 0, last
    due = began + 1
    try:
        while True:
            time.sleep(1 / RATE)
            machine = cpu(proc)
            active[str(machine[0] - recent[0])] += 1
            recent = machine
            looks += 1
            now = time.monotonic()
            done = stop.exists() or now - began > 6 * 3600
            if now < due and not done:
                continue
            series.append([int(now), *(round((b - a) / hz, 3) for a, b in zip(last, machine))])
            current = ticks(proc)
            for key, (name, value) in current.items():
                delta = value - previous.get(key, ("", 0))[1]
                if delta > 0:
                    if len(fallback) < MAX_ROWS:
                        fallback[round(now, 2), key[0], name, 1, 0] += delta
                    if name.startswith(("rattle", "antt", "incremental", "Runner.", "rustc", "java")):
                        sleeping(proc, key[0], waits)
            previous, last, due = current, machine, now + 1
            if done:
                break
    finally:
        recorder.stop()
    after = counts(proc)
    rows = recorder.rows or fallback
    kept = {
        "version": 1,
        "began": began,
        "epoch": offset,
        "seconds": now - began,
        "processors": os.cpu_count(),
        "looks": looks,
        "busy_ticks_per_look": active,
        "status": recorder.status,
        "rate": RATE if recorder.rows else hz,
        "dropped": recorder.dropped,
        "series": series,
        "waits": waits,
        "counts": {key: round(after[key] - before[key], 3) for key in sorted(before.keys() & after.keys())},
        "symbols": plain(recorder.names),
    }
    # Use one array per row. Put the cost last so it includes writing and compressing the rows too.
    with gzip.open(output, "wt", compresslevel=1) as file:
        file.write(json.dumps(kept)[:-1] + ', "rows": [')
        for i, (row, weight) in enumerate(rows.items()):
            file.write(("," if i else "") + json.dumps([*row, weight]) + "\n")
        file.write('], "cpu": ' + str(round(spent(), 3)) + "}")


def main(action, part=""):
    folder = Path(os.environ["RUNNER_TEMP"]) / "processor-samples"
    stop, result = folder / "stop", folder / "samples.json.gz"
    if action == "start":
        folder.mkdir(mode=0o700)
        subprocess.Popen(
            [sys.executable, "-B", __file__, "watch"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={
                "RUNNER_TEMP": str(folder.parent),
                "HOME": str(folder),
                "PATH": os.defpath,
                "RUNNER_TRACKING_ID": os.environ.get("RUNNER_TRACKING_ID", ""),
            },
        )
    elif action == "watch":
        work = folder / "writing"
        try:
            watch(stop, work)
        except Exception:
            (folder / "failed").touch()
            raise
        work.rename(result)
    elif action == "stop":
        if part and not part.isdecimal():
            raise ValueError("expected a part number")
        stop.touch()
        for _ in range(300):
            if (folder / "failed").exists():
                break
            if result.exists():
                suffix = "-" + part if part else ""
                shutil.copyfile(result, f"costs-samples{suffix}.json.gz")
                return
            time.sleep(0.1)
        raise TimeoutError("No samples arrived")
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(*sys.argv[1:])
