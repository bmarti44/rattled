#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""TRIAL. How a proof step's processor time divides into what the compiler does before it hands its goals to AnTT, and the rest.

    halves.py TARGET...     runs them as tests.py does, while perf looks at the whole machine
"""

import collections
import gzip
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

RATE = 299
FRONT = """syntax resolve typeck types traits elaborate borrowck lower mir expansion driver engine body known macros tokens lexer parser
    mir_library codegen_interface evaluate interpreter solver unify patterns layout""".split()
STAGES = (
    ("kernel", r"antt_judge|antt_core"),
    ("reading and hashing", r"antt_bytes|known_logic|logic_hashes"),
    ("facade", r"antt_facade|rattle_shim_antt\w*|antt"),
    ("AnTT", r"antt_\w+"),
    ("generated proofs", r"proof_terms|derivation|drafts|prover::(generated|closures|instances|select)"),
    ("goals", r"statements|goals|descriptions|quote|levels|validation|prover"),
    ("front end", "|".join(FRONT)),
)


def bare(name):
    return re.sub(r"^[<&]*(mut )?", "", name)


def stage(name):
    if name.startswith("antt_appendvec::sha_ni"):
        return "reading and hashing"
    if "::" not in name and not name.startswith("rattle_shim"):
        return None
    for title, pattern in STAGES:
        if re.match(rf"(?:{pattern})(?:::|$)", name):
            return title
    return None


def watch(found, done):
    """Which step each process is."""
    while not done.wait(0.5):
        for process in Path("/proc").glob("[0-9]*"):
            try:
                if process.name in found or (process / "comm").read_bytes() != b"rattle\n":
                    continue
                words = (process / "cmdline").read_bytes().decode(errors="replace").split("\0")
            except OSError:
                continue
            if "--output" in words[:-1]:
                found[process.name] = words[words.index("--output") + 1].split("/bin/")[-1]


def main():
    data, steps, done = "/tmp/perf.data", {}, threading.Event()
    perf = subprocess.Popen(["sudo", "perf", "record", "-q", "-a", "-e", "cpu-clock", "-F", str(RATE), "-m", "4M", "-o", data])
    looks = threading.Thread(target=watch, args=(steps, done))
    looks.start()
    ended = subprocess.run(["tools/ci/tests.py", "1", "1", *sys.argv[1:]]).returncode
    done.set()
    looks.join()
    subprocess.run(["sudo", "pkill", "-INT", "-x", "perf"])
    perf.wait()
    script = ["sudo", "perf", "script", "--no-inline", "-i", data, "-F", "comm,pid,tid,time,ip,sym"]
    lines = subprocess.Popen(script, stdout=subprocess.PIPE, text=True, errors="replace")
    each = collections.defaultdict(lambda: {"stages": collections.Counter(), "names": collections.Counter(), "last": {},
                                            "first": {}, "end": {}, "times": collections.defaultdict(collections.Counter), "zero": None})
    total = 0
    for line in lines.stdout:
        found = re.match(r"\s*(.*?)\s+(\d+)/(\d+)\s+(\d+\.\d+):\s+[0-9a-f]+ (.*)", line)
        if not found:
            continue
        total += 1
        process, thread, when, name = found[2], found[3], float(found[4]), bare(found[5])
        if process not in steps:
            continue
        it = each[process]
        it["zero"] = it["zero"] or when
        at = stage(name) or it["last"].get(thread, "start and other")
        it["last"][thread] = at
        it["stages"][at] += 1
        it["times"][int(when - it["zero"]) // 5][at] += 1
        words = re.split(r"::", re.sub(r"<.*", "", name))
        short = "::".join(words[:3])[:70]
        it["names"][(at, short)] += 1
        it["first"].setdefault(short, round(when - it["zero"], 1))
        it["end"][short] = round(when - it["zero"], 1)
    print(f"{total} samples at {RATE} a second")
    kept = []
    for process, it in sorted(each.items(), key=lambda x: -sum(x[1]["stages"].values())):
        whole = sum(it["stages"].values())
        kept.append({"step": steps[process], "seconds": whole / RATE, "stages": {k: v / RATE for k, v in it["stages"].items()},
                     "times": {k: {a: b / RATE for a, b in v.items()} for k, v in it["times"].items()},
                     "names": [[*k, v / RATE, it["first"][k[1]], it["end"][k[1]]] for k, v in it["names"].most_common()]})
        if whole < 5 * RATE:
            continue
        print(f"== {steps[process]}: {whole / RATE:.1f} processor seconds")
        print("  ", ", ".join(f"{at} {n / RATE:.1f}" for at, n in it["stages"].most_common()))
        if whole > 60 * RATE:
            print("   seconds from the start:", *(f"\n   {5 * at:4}: " + ", ".join(f"{a} {n / RATE:.1f}" for a, n in it["times"][at].most_common(5))
                                                  for at in sorted(it["times"])))
            print("   largest:", *(f"\n   {n / RATE:7.1f} s, seen from {it['first'][k[1]]} to {it['end'][k[1]]}: {k[1]} [{k[0]}]"
                                   for k, n in it["names"].most_common(70)))
    with gzip.open("halves.json.gz", "wt", encoding="utf-8") as text:
        json.dump(kept, text)
    if not kept:
        sys.exit("error: no sample belongs to a step")
    sys.exit(ended)


main()
