#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read either proof-family-v1 blocks or historical cold proof measurements."""

import argparse
import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

TARGETS = [
    "proving/proof-terms:proof_terms",
    "backend/codegen/baseline:x64_backend",
    "elaborate:elaborate",
    "typeck:typeck",
    "types:types",
    "borrowck:borrowck",
    "proving/statements:statements",
    "proving/prover:prover",
]
START = re.compile(r"(?:^|\s)proof-family-v1(?:\s|$)")
WORD = re.compile(r"[a-zA-Z0-9_?.-]{1,160}")


def numbers(fields, count):
    if len(fields) != count or any(not re.fullmatch("[0-9]{1,20}", x) for x in fields):
        raise ValueError(f"expected {count} bounded unsigned integers")
    return tuple(map(int, fields))


def blocks(lines):
    """Use PID only to check a contiguous report. Sandboxes can reuse the number."""
    active = None
    for n, line in enumerate(lines, 1):
        if not (start := START.search(line)):
            continue
        fields = line[start.end() :].split()
        if len(fields) < 2 or not re.fullmatch("[0-9]{1,10}", fields[0]) or not WORD.fullmatch(fields[1]):
            raise ValueError(f"malformed row at line {n}")
        pid, label, *values = fields
        if label == "begin":
            if active or not values or not WORD.fullmatch(values[0]):
                raise ValueError(f"malformed or overlapping header at line {n}")
            active = pid
            owner = values[0]
            total = numbers(values[1:], 4)
            groups = {}
        elif active != pid:
            raise ValueError(f"row outside matching block at line {n}")
        elif label == "end":
            actual = tuple(sum(v[i] for v in groups.values()) for i in range(4))
            if values or not groups or actual != total:
                raise ValueError(f"block totals disagree at line {n}")
            yield owner, total, groups
            active = None
        else:
            row = numbers(values, 16)
            count, reused, elab, kernel, small, peak, steps = row[:7]
            if (label in groups or len(groups) >= 32 or reused > count or not count
                    or max(small, peak) > elab + kernel or sum(row[10:]) != steps):
                raise ValueError(f"inconsistent metrics at line {n}")
            groups[label] = row
    if active:
        raise ValueError("truncated proof-family-v1 block")


def report(lines, selected):
    count = 0
    for name, totals, groups in blocks(lines):
        if selected and name not in selected:
            continue
        count += 1
        worker = sum(totals[2:])
        print(f"{name}    declarations {totals[0]}    reused {totals[1]}    worker s {worker/1e6:.3f}")
        print("family                 count  reused  share%   elab_s kernel_s   <10ms_s  peak_s  "
              "elab_M kernel_M  gen_M   metas  signature terms unification clauses confirmation zonking")
        for key, row in sorted(groups.items(), key=lambda kv: -sum(kv[1][2:4])):
            k, reused, elab, kernel, small, peak, e, check, gen, metas, *phases = row
            pct = (elab + kernel) * 100 / (worker or 1)
            print(f"{key:21} {k:6d} {reused:7d} {pct:7.2f} {elab/1e6:8.3f} {kernel/1e6:8.3f} "
                  f"{small/1e6:9.3f} {peak/1e6:7.3f} {e/1e6:7.2f} {check/1e6:8.2f} {gen/1e6:6.2f} "
                  f"{metas:7d}  " + " ".join(f"{p/1e6:.3f}" for p in phases))
        print()
    if count == 0:
        raise ValueError("no matching complete proof-family-v1 blocks")
    print("Worker times overlap. <10ms_s counts time in declarations shorter than 10 ms.")
    print("Steps including the six elaboration phases are in millions and exclude reused declarations.")


def coverage(path):
    print(f"{path.parent.name}    Worker wall seconds from the same check, percentages of those seconds")
    print("theorem         decls  workers_s  elab_s kernel_s   top8_mod_s     %  top8_decl_s     %")
    data = None
    for line in path.read_text(errors="replace").splitlines():
        word = line.split()
        if len(word) == 9 and word[0] == "antt-time-v1" and word[2] == "check":
            pid = word[1]
            data = numbers(word[5:], 4)
            times = defaultdict(list)
        elif len(word) == 9 and word[0] == "antt-time-v1" and word[2] in {"module", "declaration"}:
            if data and word[1] == pid:
                times[word[2]].append(sum(numbers(word[5:7], 2)))
        elif len(word) == 4 and word[0] == "rattle-time-v1" and word[2] == "theorem.prove":
            if not data or any(len(times[k]) != 8 for k in ("module", "declaration")):
                raise ValueError("expected the complete check preceding theorem.prove")
            decls, _, elab, kernel = data
            total = elab + kernel
            m, d = (sum(times[k]) for k in ("module", "declaration"))
            print(f"{word[1]:15} {decls:6} {total/1e6:10.2f} {elab/1e6:7.2f} {kernel/1e6:8.2f} "
                  f"{m/1e6:12.2f} {100*m/total:5.2f} {d/1e6:12.2f} {100*d/total:5.2f}")
            data = None


def baseline(base):
    costs = {target: {} for target in TARGETS}
    jobs = list(base.glob("p298all/part-*/proofs-*.json.gz"))
    if len(jobs) != 21:
        raise ValueError("expected all 21 p298 profiles")
    totals = {}
    for f in jobs:
        part = int(f.parent.name.split("-")[1])
        with gzip.open(f) as src:
            metrics = json.load(src)
        totals[part] = metrics["kinds"].get("RattleTheorem", [0, 0])[1] or 0
        for target in TARGETS:
            suffix = "/compiler/" + target.replace(":", "/") + ".theorem"
            matched = [v for k, v in metrics["steps"].items() if k.endswith(suffix)]
            if matched:
                costs[target][part], = matched
    print("p298 selected compiler theorem actions, sampled CPU seconds from steps")
    print("theorem               total_cpu_s  part2_cpu_s   part12_cpu_s   parts")
    for target, rows in costs.items():
        print(f"{target.split(':')[1]:20} {sum(rows.values()):12.1f} {rows.get(2,0):12.1f} {rows.get(12,0):14.1f}   "
              + ",".join(map(str, sorted(rows))))
    print(f"Bazel kinds totals, part 2 theorem CPU s {totals[2]:.1f}    part 12 theorem CPU s {totals[12]:.1f}")
    print("part   theorem            action_s    process_s   cpu_s/process_s")
    for n in (2, 12):
        with gzip.open(base / f"p298all/part-{n}/profile-{n}.gz") as f:
            events = json.load(f)["traceEvents"]
        processes = defaultdict(list)
        for ev in events:
            if ev.get("name") == "subprocess.run":
                processes[ev["tid"]].append(ev)
        for target in TARGETS:
            label = "Checking the theorem of //compiler/" + target
            a, = (ev for ev in events if ev.get("cat") == "action processing" and ev["name"] == label)
            proc = sum(p["dur"] for p in processes[a["tid"]] if a["ts"] <= p["ts"]
                       and p["ts"] + p["dur"] <= a["ts"] + a["dur"]) / 1e6
            print(f"{n:4d}   {target.split(':')[1]:16} {a['dur']/1e6:10.2f} {proc:12.2f} {costs[target][n]/proc:17.2f}")
    for log in ("attempts-prover", "groups-timed"):
        coverage(base / log / "job.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="pm351 directory containing p298all and the two public trial logs")
    parser.add_argument("crates", nargs="*", help="filter complete family blocks read from standard input")
    args = parser.parse_args()
    try:
        if args.baseline:
            baseline(args.baseline)
        else:
            report(sys.stdin, args.crates)
    except (ValueError, OSError) as error:
        sys.exit(f"unusable measurements: {error}")
