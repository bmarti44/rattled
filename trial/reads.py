#!/usr/bin/env python3
"""TRIAL. What an empty proved program and a small one read and do in the theorem and in the verdict.

    reads.py RATTLE OUT    RATTLE is the rattle/ folder of an unpacked release, OUT gets the raw files

1. Seconds, processor seconds, memory and page faults with 1, 2 and 4 threads, each in an empty folder.
2. Once under strace with a log for each thread, so that no call is split in two: how many bytes it reads of each file, by
   region (the step's own head, the interface's head, its parts), by thread, and which parts something other than the scan
   for damage asks for.
3. Once under perf with 1 and with 4 threads. The samples stay whole, and the number that were lost is said.
"""

import bisect
import collections
import json
import os
import re
import shutil
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

RATTLE, OUT = (Path(it).resolve() for it in sys.argv[1:3])
REAL = RATTLE / "build/rattle"
LIBRARY = RATTLE / "build/release/library"
SPEED = Path(__file__).resolve().parent.parent / "tools/ci/speed"
WORK = Path("/tmp/fixed")
ROUNDS = int(os.environ.get("ROUNDS", "5"))
WRAPPER = f"""#!/bin/bash
printf '%s\\0' "$@" > "$ARGUMENTS/$1"
exec {REAL} "$@"
"""


def said(*words, **more):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words))[:400]}\nstatus {done.returncode}\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}")
    return done.stdout


def fresh(name):
    folder = WORK / name
    subprocess.run(["sudo", "rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    return folder


def commands(program):
    folder = fresh("arguments")
    said(WORK / "rattle/rattle-run", "--output", folder / "made", program, env={**os.environ, "ARGUMENTS": str(folder)})
    return {step: (folder / step).read_text().split("\0")[:-1] for step in ("theorem", "verdict")}


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def measure(words):
    numbers = WORK / "numbers"
    said("/usr/bin/time", "--quiet", "-f", "%e %U %S %M %R", "-o", numbers, REAL, *words)
    seconds, user, system, kib, faults = map(float, numbers.read_text().split())
    return {"seconds": seconds, "user": user, "system": system, "mib": kib / 1024, "faults": faults}


def shown(samples):
    values = [it["seconds"] for it in samples]
    mid = lambda what: statistics.median(it[what] for it in samples)
    return (f"{mid('seconds'):5.2f} s ({min(values):.2f} to {max(values):.2f}), user {mid('user'):5.2f} s, system {mid('system'):5.2f} s, "
            f"{mid('mib'):5.0f} MiB, {mid('faults') / 1000:5.0f}k faults")


class Regions:
    """Where in a .theorem or .contracts file its own head, its interface's head and each part lie."""

    def __init__(self, path):
        with open(path, "rb") as file:
            size = os.path.getsize(path)
            file.seek(size - 8)
            tail = struct.unpack("<Q", file.read(8))[0]
            self.own = size - 8 - tail
            file.seek(self.own)
            numbers = file.read(32)
            head = file.read(int(numbers[16:], 16))
        rest, at = head[head.index(b"\0") + 1 :], 0

        def number():
            nonlocal at
            at += 8
            return struct.unpack_from("<Q", rest, at - 8)[0]

        self.body = self.own + 32 + len(head)
        self.starts, self.names, place = [], [], self.body
        for _ in range(number()):
            length = number()
            name = rest[at : at + length].decode()
            at += length
            self.starts.append(place)
            self.names.append(name)
            place += number()
        self.end = place

    def region(self, offset):
        return "own head" if offset < self.own else "interface head" if offset < self.body else "parts" if offset < self.end else "end"

    def part(self, offset):
        return self.names[bisect.bisect_right(self.starts, offset) - 1]


def merged(ranges):
    total, last = 0, -1
    for start, end in sorted(ranges):
        start = max(start, last)
        if end > start:
            total += end - start
            last = end
    return total


def trace(program, step, words, threads):
    logs = fresh("strace")
    began = time.time()
    said("strace", "-ff", "-ttt", "-T", "-y", "-s", "0", "-o", logs / "t", "-e",
         "trace=openat,open,read,pread64,mmap,munmap,madvise,statx,newfstatat,stat,lstat,access,getdents64,write,clone,clone3,rename", REAL, *words)
    calls = collections.Counter()
    regions, reads = {}, []  # (when, thread, path, offset, size)
    position = {}
    for log in sorted(logs.iterdir()):
        thread = log.name[2:]
        for line in log.open(errors="replace"):
            found = re.match(r"(\d+\.\d+) (\w+)\((.*)\) += (-?\d+|0x[0-9a-f]+)", line)
            if not found:
                continue
            when, call, rest, result = float(found[1]) - began, found[2], found[3], found[4]
            calls[call] += 1
            if call in ("read", "pread64") and int(result) > 0:
                path = re.match(r"\d+<(.*?)>, ", rest)
                if not path:
                    continue
                size = int(result)
                if call == "pread64":
                    offset = int(rest.rsplit(", ", 1)[1])
                else:
                    key = (thread, path[1])
                    offset = position.get(key, 0)
                    position[key] = offset + size
                reads.append((when, thread, path[1], offset, size))
    first = min(it[0] for it in reads)
    with (OUT / f"{program}.{step}.reads").open("w") as file:
        for when, thread, path, offset, size in sorted(reads):
            file.write(f"{when - first:.4f} {thread} {offset} {size} {path}\n")
    print(f"-- {program}, {step}, {threads} threads: system calls {dict(calls.most_common())}")

    # A thread that scans reads a file's parts from the first to the last, one MiB at a time.
    by_thread = collections.defaultdict(list)
    for it in reads:
        by_thread[it[1], it[2]].append(it)
    totals = collections.defaultdict(lambda: [0, [], set(), 1e9, 0])
    asked = collections.defaultdict(list)
    for (thread, path), own in by_thread.items():
        name = Path(path).name
        is_split = str(LIBRARY) in path and name.endswith((".theorem", ".contracts")) or path.startswith(str(WORK)) and name.endswith(".theorem")
        if is_split and path not in regions:
            regions[path] = Regions(path)
        place = regions.get(path)
        in_parts = sum(it[4] for it in own if place and place.region(it[3]) == "parts")
        scans = bool(place) and in_parts > 0.95 * (place.end - place.body) and place.end > place.body
        for when, _, _, offset, size in own:
            if place:
                kind = place.region(offset)
                kind = "parts, the scan" if kind == "parts" and scans else "parts, asked for" if kind == "parts" else kind
                what = f"{name}: {kind}"
                if kind == "parts, asked for":
                    asked[name, place.part(offset)].append((offset, offset + size))
            elif "/logic.checked/" in path:
                what = "logic.checked: *" + Path(path).suffix
            elif "/release/logic/" in path:
                what = "logic: sources"
            else:
                what = "other" if "/release/" not in path else name
            entry = totals[what]
            entry[0] += size
            entry[1].append((path, offset, size))
            entry[2].add(thread)
            entry[3], entry[4] = min(entry[3], when - first), max(entry[4], when - first)
    for what, (size, places, own, start, end) in sorted(totals.items(), key=lambda it: -it[1][0]):
        files = collections.defaultdict(list)
        for path, offset, length in places:
            files[path].append((offset, offset + length))
        once = sum(map(merged, files.values()))
        print(f"   {size / 2**20:8.2f} MiB in {len(places):6} reads, {once / 2**20:8.2f} MiB of it once, {len(files):5} files, {len(own):3} threads, {start:6.2f} to {end:6.2f} s: {what}")
    print("   the parts that something asked for:")
    most = sorted(((merged(it), key) for key, it in asked.items()), reverse=True)
    for size, (name, part) in most[:40]:
        place = next(it for path, it in regions.items() if Path(path).name == name)
        index = place.names.index(part)
        whole = (place.starts[index + 1] if index + 1 < len(place.starts) else place.end) - place.starts[index]
        print(f"      {size / 2**20:7.2f} of {whole / 2**20:7.2f} MiB: {name} {part}")
    print(f"      {sum(it[0] for it in most) / 2**20:.2f} MiB in {len(most)} parts", flush=True)


def profile(program, step, words, threads, how):
    """`how` is perf's way to follow the calls, or none for each sample's own function."""
    data = WORK / "perf.data"
    subprocess.run(["sudo", "rm", "-f", str(data)], check=True)
    perf = ["sudo", "--preserve-env", "perf"]
    graph = ["--call-graph", how] if how else []
    done = subprocess.run([*perf, "record", "-F", "997", "-m", "64M", *graph, "-o", str(data), "--", str(REAL), *words],
                          capture_output=True, text=True, check=False)
    name = how.split(",")[0] or "leaf"
    target = OUT / f"{program}.{step}.{threads}.{name}.perf.zst"
    subprocess.run(f"sudo perf script --no-inline -i {data} -F tid,time,ip,sym 2> /dev/null | zstd -q -o {target}", shell=True, check=True)
    print(f"-- {program}, {step}, {threads} threads, {name}: {done.stderr.strip().splitlines()[-1:]}", flush=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    (WORK / "rattle/build").mkdir(parents=True)
    shutil.copy(RATTLE / "rattle-run", WORK / "rattle/rattle-run")
    (WORK / "rattle/build/release").symlink_to(RATTLE / "build/release")
    wrapper = WORK / "rattle/build/rattle"
    wrapper.write_text(WRAPPER)
    wrapper.chmod(0o755)
    sources = fresh("programs")
    (sources / "empty.rt").write_text("fn main() {}\n")
    shutil.copy(SPEED / "words.rs", sources / "words.rs")

    results = {}
    for name in ("empty", "words"):
        steps = commands(next(sources.glob(f"{name}.r?")))
        for threads in (1, 2, 4):
            samples = collections.defaultdict(list)
            for _ in range(ROUNDS):
                folder = fresh("steps")
                for step, words in steps.items():
                    samples[step].append(measure(placed(words, folder, threads)))
            for step, own in samples.items():
                results[f"{name} {step} {threads}"] = own
                print(f"{name:6} {threads} threads {step:8} {shown(own)}", flush=True)
        for how in os.environ["HOW"].split(";"):
            for threads in (1, 4):
                folder = fresh("steps")
                for step, words in steps.items():
                    profile(name, step, placed(words, folder, threads), threads, how)
        if name == "empty" and os.environ.get("TRACE"):
            folder = fresh("steps")
            for step, words in steps.items():
                trace(name, step, placed(words, folder, 4), 4)
    (OUT / "reads.json").write_text(json.dumps(results))


main()
