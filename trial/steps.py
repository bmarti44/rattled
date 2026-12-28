#!/usr/bin/env python3
"""TRIAL. How long the steps of these targets take with a dev build of the compiler and with an O3 build of the same sources.

    steps.py TARGET...

tools/ci/get-compiler has just made the O3 build, as a run of all tests does. This makes the dev build beside it, by the same
published compiler. Then it runs the targets' tests as a run of tests does, with one and the other: dev, O3, O3, dev. What
no compiler of ours has a part in, such as Cargo's and rustc's steps, is built before. It takes the time of each step from
Bazel's profile: how long its process ran. A comparison is worth nothing if the two aren't what they are called, so this
looks at each program first, and ends with an error if one isn't.
"""

import bisect
import collections
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RATTLE, KEPT = HERE / "rattle", HERE / "both"
OWN = re.compile(r"(rattle::(build|bodies|main|run)|cli|driver|link|objects|parallel|codegen::(program|separate|build|seen)|specializer|resolve|mir_library|encoding|abi|tables|object)\b")
FEWEST_OF_A_DEV_BUILD = 3700  # functions of OWN's crates: release 0.1.0 has 2,598, the dev build of 438547f9bd 5,308
# Process minutes of the complete run of batch 27 by kind of step, on the large machine.
WHOLE = {"RattleTheorem": 658.0, "TestRunner": 494.4, "RattleVerdict": 377.3, "RattleContracts": 147.3, "RattleTyping": 75.3, "RattleObject": 57.8,
         "RattleBodies": 56.4, "RattlePublish": 37.1, "RattleMir": 25.3, "RattleLink": 24.6, "RattleInterface": 19.4, "RattleBuild": 17.6, "RattleLogic": 15.1}
ALL_OF_IT = 2109.5


def functions(file):
    """The names and sizes of a program's functions."""
    data = file.read_bytes()
    shoff = struct.unpack_from("<Q", data, 0x28)[0]
    shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    for _, kind, _, _, offset, size, link, _, _, each in sections:
        if kind != 2:
            continue
        strings = sections[link][4]
        for at in range(offset, offset + size, each):
            name, info, _, _, _, length = struct.unpack_from("<IBBHQQ", data, at)
            if info & 15 == 2 and length:
                yield data[strings + name : data.index(b"\0", strings + name)].decode(errors="replace"), length


def kind_of(name, file):
    count = sum(1 for it, size in functions(file) if OWN.match(it) and size >= 120 and "Drop::drop" not in it and not it.endswith(".thunk"))
    kind = "dev" if count >= FEWEST_OF_A_DEV_BUILD else "O3"
    print(f"RESULT {name}: SHA-256 {hashlib.sha256(file.read_bytes()).hexdigest()}, {file.stat().st_size:,} bytes, {count:,} functions of its own: {kind}", flush=True)
    if kind != name:
        sys.exit(f"error: the {name} build is none")


def steps(profile):
    """Each step's kind, name and seconds that its processes ran."""
    events = json.load(gzip.open(profile))["traceEvents"]
    ran = collections.defaultdict(list)
    for it in events:
        if it.get("ph") == "X" and it.get("name") == "subprocess.run":
            ran[it["tid"]].append((it["ts"], it.get("dur", 0)))
    for each in ran.values():
        each.sort()
    for it in events:
        if it.get("ph") == "X" and it.get("cat") == "action processing":
            start, end, mine = it["ts"], it["ts"] + it.get("dur", 0), ran[it["tid"]]
            took = 0
            for ts, dur in mine[bisect.bisect_left(mine, (start, 0)) :]:
                if ts >= end:
                    break
                took += dur
            if took:
                yield it.get("args", {}).get("mnemonic", "?"), it["name"], took / 1e6


targets = sys.argv[1:]
KEPT.mkdir()
shutil.copy2(RATTLE / "build/rattle", KEPT / "O3")
made = time.monotonic()
subprocess.run(["bash", "-euo", "pipefail", "-c", """
source bootstrap/steps.sh
export ANTT_CACHE_DIR=$PWD/build/antt-cache
mkdir -p build/dev
optimize build/last build/dev
link build/last build/dev rattle --image "$image"
"""], cwd=RATTLE, check=True)
print(f"RESULT a dev build's last stage took {time.monotonic() - made:.0f} s", flush=True)
shutil.copy2(RATTLE / "build/dev/rattle", KEPT / "dev")
for name in ("dev", "O3"):
    kind_of(name, KEPT / name)
print("RESULT", subprocess.run("nproc; grep -m1 'model name' /proc/cpuinfo", shell=True, capture_output=True, text=True).stdout.replace("\n", " "), flush=True)

query = ["bazelisk", "query", "--noshow_progress", f"kind('^(rust_|cargo_|cc_).* rule$', deps(set({' '.join(targets)})))"]
before = subprocess.run(query, cwd=RATTLE, check=True, capture_output=True, text=True).stdout.split()
print(f"{len(before)} targets of Cargo and rustc are built first", flush=True)
if before:
    subprocess.run(["bazelisk", "build", "--noshow_progress", *before], cwd=RATTLE)

times, walls, bad = collections.defaultdict(lambda: collections.defaultdict(list)), collections.defaultdict(list), 0
each = collections.defaultdict(lambda: collections.defaultdict(list))
for number, name in enumerate(("dev", "O3", "O3", "dev"), 1):
    shutil.copy2(KEPT / name, RATTLE / "build/rattle")
    began = time.monotonic()
    ended = subprocess.run([sys.executable, "tools/ci/tests.py", "1", "1", "--nocache_test_results", "--define=checked=off", *targets], cwd=HERE).returncode
    walls[name].append(time.monotonic() - began)
    bad |= ended
    shutil.move(HERE / "profile-1.gz", HERE / f"round-{number}-{name}.gz")
    shutil.move(HERE / "results-1-of-1.json", HERE / f"round-{number}-{name}.json")
    sums = collections.Counter()
    for kind, step, took in steps(HERE / f"round-{number}-{name}.gz"):
        sums[kind] += took
        each[step][name].append(took)
    for kind, took in sums.items():
        times[kind][name].append(took)
    print(f"RESULT round {number}, {name}: {walls[name][-1]:.0f} s on the clock, {sum(sums.values()):.0f} s of processes, ended with {ended}", flush=True)

mean = lambda values: sum(values) / len(values)
print("RESULT kind of step, s of processes with dev (each round), with O3, O3 / dev, share of a complete run")
hoped = known = 0
for kind, both in sorted(times.items(), key=lambda it: -mean(it[1].get("dev", [0]))):
    if len(both.get("dev", ())) < 2 or len(both.get("O3", ())) < 2:
        continue
    ratio = mean(both["O3"]) / mean(both["dev"])
    print(f"RESULT {kind:22} {' '.join(f'{it:7.1f}' for it in both['dev'])} | {' '.join(f'{it:7.1f}' for it in both['O3'])} | {ratio:5.2f} | {WHOLE.get(kind, 0) / ALL_OF_IT:.1%}")
    if kind in WHOLE:
        hoped += WHOLE[kind] * (1 - ratio)
        known += WHOLE[kind]
print(f"RESULT computed for a complete run's {ALL_OF_IT:,.0f} process minutes: {hoped:.0f} fewer, {hoped / ALL_OF_IT:.1%}, from the kinds that take {known / ALL_OF_IT:.0%} of them")
print(f"RESULT on the clock: dev {' '.join(f'{it:.0f}' for it in walls['dev'])}, O3 {' '.join(f'{it:.0f}' for it in walls['O3'])} s")
print("RESULT the longest steps: dev, O3")
for step, both in sorted(each.items(), key=lambda it: -mean(it[1].get("dev", [0])))[:45]:
    print(f"RESULT   {' '.join(f'{it:6.1f}' for it in both['dev']):15} | {' '.join(f'{it:6.1f}' for it in both['O3']):15} | {step[:110]}")
sys.exit(bad)
