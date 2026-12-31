#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tools.py name ORDINARY MADE RESULT | top SCRIPT BINARY | summary TIMES

name: an image with the build ID of the ordinary one, so that AnTT takes the ordinary compiler's inputs. Only for this job.
top: where a replay's time goes, from `perf script`. summary: the job's numbers, from what the runs left in TIMES.
"""
import collections
import json
import re
import statistics
import struct
import subprocess
import sys
from pathlib import Path


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


def build_id(data):
    """Where the 20 bytes of the build ID are in a little-endian ELF file of 64 bits."""
    need(data[:6] == b"\x7fELF\x02\x01", "not such an ELF file")
    table, = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = set()
    for i in range(count):
        kind, _, offset, _, _, length = struct.unpack_from("<IIQQQQ", data, table + i * size)
        at, end = offset, offset + length
        while kind == 4 and at + 12 <= end:
            name, desc, note = struct.unpack_from("<III", data, at)
            start = at + 12 + (name + 3) // 4 * 4
            if note == 3 and data[at + 12:at + 12 + name] == b"GNU\0":
                need(desc == 20, "another kind of build ID")
                found.add(start)
            at = start + (desc + 3) // 4 * 4
    need(len(found) == 1, f"{len(found)} build IDs")
    return found.pop()


def rename(ordinary, made, result):
    old, new = Path(ordinary).read_bytes(), bytearray(Path(made).read_bytes())
    a, b = build_id(old), build_id(new)
    need(old[a:a + 20] != new[b:b + 20], "the recorder changed nothing")
    new[b:b + 20] = old[a:a + 20]
    Path(result).write_bytes(new)
    Path(result).chmod(0o755)


# The files whose lines are the kernel's own, so that an inlined helper of `core` counts for its user.
OWN = re.compile(r"/kernels/judge/src/([a-z_/]+\.rs:\d+)")


def top(script, binary):
    """Of the samples below the kernel's door: own time by function, what the system does and for which place, time in or below."""
    base = {}
    for line in subprocess.run(["nm", binary], capture_output=True, text=True, check=True).stdout.splitlines():
        words = line.split()
        if len(words) == 3:
            base.setdefault(words[2], int(words[0], 16))
    rows, chain = [], []
    with open(script) as file:
        for line in [*file, ""]:
            words = line.split()
            if words and re.fullmatch(r"[0-9a-f]+", words[0]) and len(words) > 1:
                symbol, _, offset = words[1].partition("+")
                chain.append((symbol, int(offset or "0", 16), "[kernel" in line or "[guest.kernel" in line))
            elif chain:
                rows.append(chain)
                chain = []
    all_of_them = len(rows)
    door = re.compile(r"antt_judge4door.*8exchange$|antt_judge::door::Door.*exchange")
    rows = [chain for chain in rows if any(door.search(symbol) for symbol, _, _ in chain)]
    need(rows, "no sample has the kernel's door in its chain")
    own, inner, system, below, places, wanted = (collections.Counter() for _ in range(6))
    for chain in rows:
        user = [frame for frame in chain if not frame[2]]
        in_system = len(user) < len(chain)
        how = "page fault" if any("page_fault" in s for s, _, k in chain if k) else "system call" if in_system else ""
        first = next((frame for frame in user if "antt_judge" in frame[0]), user[0])
        own["the system: " + how if in_system else user[0][0]] += 1
        # (a caller's address is that after the call)
        key = (first[0], first[1] - (0 if first is user[0] else 1))
        wanted[key] += 1
        (system if in_system else inner)[(how, key)] += 1
        below.update({symbol for symbol, _, _ in user})
    keys = [key for key in wanted if key[0] in base]
    told = {}
    asked = "\n".join(hex(base[symbol] + offset) for symbol, offset in keys)
    said = subprocess.run(["addr2line", "-a", "-i", "-e", binary], input=asked, capture_output=True, text=True, check=True).stdout
    blocks = re.split(r"(?m)^0x[0-9a-f]+\n", said)[1:]
    need(len(blocks) == len(keys), "addr2line left some out")
    for key, block in zip(keys, blocks):
        lines = OWN.findall(block)
        told[key] = lines[0] if lines else (block.split("\n")[0].rsplit("/", 1)[-1] or "?")
    for (how, key), n in system.items():
        places[f"{how}: {told.get(key, '?')} in {short(key[0])}"] += n
    lines = collections.Counter()
    for (_, key), n in inner.items():
        lines[f"{told.get(key, '?')} in {short(key[0])}"] += n
    total = len(rows)
    print(f"{total} samples below the kernel's door, of {all_of_them} of the whole replay")
    for title, table, most in [("own time by function", own, 45), ("what the system does, and for which place", places, 25),
                               ("own time by line", lines, 60), ("time in or below", below, 80)]:
        print(f"\n== {title}")
        for name, n in table.most_common(most):
            print(f"{100 * n / total:6.2f}% {n:7d}  {short(name)}")


def short(name):
    found = re.search(r"antt_judge(.*)$", name)
    return re.sub(r"(?<=[a-z_])\d+(?=[A-Z])|Nt|NtB\w+?_", " ", found[1]).strip()[:90] if found else name[:90]


def usage(file):
    *_, last = file.read_text().splitlines()
    clock, user, system, memory, status = last.split(",")
    return dict(clock_s=float(clock), user_s=float(user), system_s=float(system), peak_mib=int(memory) // 1024, status=int(status))


def replayed(file):
    text = file.read_text()
    m = re.search(r"frames (\d+), other than recorded (\d+)\n.*cpu ([\d.]+) s, instructions ([\d.]+) G, cycles ([\d.]+) G\n"
                  r"user ([\d.]+) s, system ([\d.]+) s, pages (\d+)\nwhen recorded: ([\d.]+) s", text)
    need(m, f"{file} has no result")
    names = ("frames", "others", "cpu_s", "instructions_g", "cycles_g", "user_s", "system_s", "pages", "recorded_s")
    return dict(zip(names, [int(m[1]), int(m[2]), *map(float, m.groups()[2:])]))


def summary(times):
    out = dict(theorems={}, replays={}, problems=[])
    for file in sorted(times.glob("theorem-*.usage")):
        name = file.stem.removeprefix("theorem-")
        row = usage(file)
        found = re.findall(r"(?m)^antt-time-v1 \d+ check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", file.with_suffix(".log").read_text(errors="replace"))
        if len(found) == 1:
            row.update(zip(("workers", "check_us", "declarations", "reused", "elaborator_us", "kernel_us"), map(int, found[0])))
        out["theorems"][name] = row
        if row["status"]:
            out["problems"].append(f"{name} ended with {row['status']}")
    runs = collections.defaultdict(lambda: collections.defaultdict(list))
    for file in sorted(times.glob("replay-*.txt")):
        _, crate, arm, _ = file.stem.split("-")
        try:
            row = replayed(file)
        except SystemExit as error:
            out["problems"].append(str(error))
            continue
        runs[crate][arm].append(row)
        if row["others"]:
            out["problems"].append(f"{file.stem}: {row['others']} answers differ from the recorded ones")
    for crate, arms in runs.items():
        middle = {arm: {key: round(statistics.median(row[key] for row in rows), 3) for key in rows[0]} | {"runs": [row["cpu_s"] for row in rows]}
                  for arm, rows in arms.items()}
        out["replays"][crate] = middle
        whole = out["theorems"].get(crate + "-recorded")
        if whole:
            # (what the kernel took while the step ran, as each of its threads measured it)
            whole["judge_s"] = next(iter(middle.values()))["recorded_s"]
            whole["judge_percent"] = round(100 * whole["judge_s"] / (whole["user_s"] + whole["system_s"]), 2)
        if "base" in middle:
            for arm, row in middle.items():
                row["less_than_base_percent"] = round(100 * (1 - row["cpu_s"] / middle["base"]["cpu_s"]), 2)
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    command, *words = sys.argv[1:]
    if command == "name":
        rename(*words)
    elif command == "top":
        top(*words)
    else:
        need(command == "summary", "no such command")
        summary(Path(*words))
