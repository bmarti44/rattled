#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read explicit grind-work-v1 logs. Timed phases can overlap and include probe overhead."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import re

from schema import COLUMNS, FOCUS, MODES, PHASES, VERSION

THEOREMS = {"theorem:resolve", "theorem:simplify"}


def insist(test, problem):
    if not test:
        raise ValueError(problem)


def bucket(words, where):
    insist(len(words) == len(COLUMNS) and all(w.isdecimal() for w in words),
           f"{where} expected {len(COLUMNS)} unsigned integers")
    row = Counter(dict(zip(COLUMNS, map(int, words))))
    insist(row["runs"] > 0, f"{where} empty bucket")
    for name in PHASES:
        insist(row[name + "_ns"] <= row["run_ns"] and (row[name] or not row[name + "_ns"]),
               f"{where} impossible duration for {name}")
    insist(276 * row["mark"] == row["mark_words"] <= row["mark_capacity"],
           f"{where} unexpected R350 checkpoint width")
    for left, right in [("added", "add"), ("seen", "see"), ("join_one", "join"),
                        ("class_one", "class"), ("class", "class_terms"), ("read_miss", "read"),
                        ("node_new", "node"), ("spine_nonempty", "spine"),
                        ("spine_nonempty", "spine_args"), ("pairs_small", "pairs"),
                        ("forms_one", "forms"), ("ways_one", "ways"), ("signatures_nonempty", "signatures")]:
        insist(row[left] <= row[right], f"{where} {left} > {right}")
    insist(row["read_direct"] + row["read_more"] <= row["read_miss"], f"{where} inconsistent reads")
    return row


def read(path, pids=None, theorems=False):
    current = "untagged"
    names = {}
    pending = {}
    done = set()
    workers = Counter()
    totals = defaultdict(lambda: defaultdict(Counter))
    with path.open(errors="replace") as file:
        for i, line in enumerate(file, 1):
            if line.startswith("INFO: From "):
                action = re.search(r"Checking the (\w+) of //.*:([^:]+):$", line)
                current = ":".join(action.groups()) if action else "untagged"
            if VERSION not in line or (theorems and current not in THEOREMS):
                continue
            where = f"{path.name} line {i}"
            parts = line.split()
            insist(len(parts) >= 4 and parts[0] == VERSION and parts[1].isdigit() and
                   re.fullmatch(r"ThreadId\(\d+\)", parts[2]), f"{where} invalid header")
            pid = int(parts[1])
            if pids and pid not in pids:
                continue
            key, label, words = (pid, parts[2]), parts[3], parts[4:]
            insist(names.setdefault(pid, current) == current, f"{where} PID used in two actions")
            if label == "begin":
                insist(not words and key not in pending and key not in done, f"{where} duplicate start")
                pending[key] = {}
                continue
            insist(key in pending, f"{where} no worker start")
            records = pending[key]
            if label == "end":
                insist(words == [str(len(records))], f"{where} lost worker records")
                total = sum((records.get(mode, Counter()) for mode in MODES), Counter())
                focus = sum((records.get(name, Counter()) for name in FOCUS), Counter())
                insist(total["runs"] and all(focus[k] <= total[k] for k in COLUMNS), f"{where} invalid focus")
                for mode, stats in records.items():
                    totals[pid][mode].update(stats)
                del pending[key]
                done.add(key)
                workers[pid] += 1
            else:
                insist(label in MODES + FOCUS and label not in records, f"{where} invalid or repeated bucket")
                records[label] = bucket(words, where)
    insist(not pending, f"{path.name} unfinished workers {list(pending)[:12]}")
    insist(done, f"{path.name} no complete workers")
    insist(not pids or set(pids) == set(names), f"{path.name} missing selected PID")
    return names, workers, totals


def pct(value, base):
    return f"{100 * value / base:6.2f}%" if base else "      -"


def describe(title, groups):
    print(f"\n{title}")
    print("  mode               runs        run s    mark    back  settle  follow   round     fit    read    take")
    total = sum((groups.get(mode, Counter()) for mode in MODES), Counter())
    for mode in (*MODES, "total", *FOCUS):
        row = total if mode == "total" else groups.get(mode)
        if not row:
            continue
        phases = " ".join(pct(row[p + "_ns"], row["run_ns"]) for p in PHASES)
        print(f"  {mode:15} {row['runs']:7,} {row['run_ns'] / 1e9:12.6f} {phases}")
    print("  Timed operations     invocations   elapsed s")
    for phase in PHASES:
        print(f"    {phase:18} {total[phase]:11,} {total[phase + '_ns'] / 1e9:11.6f}")
    print("  Checkpoint words written %s, supplied capacity %s, spare bytes summed over calls %s." %
          tuple(f"{v:,}" for v in (total["mark_words"], total["mark_capacity"],
                                   8 * (total["mark_capacity"] - total["mark_words"]))))
    print("  add {add:,} ({added:,} already added), see {see:,} ({seen:,} already seen), file {file:,}.".format_map(total))
    print("  Singletons among joins {join_one:,}/{join:,}, class snapshots {class_one:,}/{class:,} ({class_terms:,} elements).".format_map(total))
    print("  Reads {read:,}, misses {read_miss:,}, immediate after first begin {read_direct:,}, queued {read_more:,}.".format_map(total))
    print("  New nodes {node_new:,}/{node:,}, nonempty spines {spine_nonempty:,}/{spine:,} ({spine_args:,} arguments).".format_map(total))
    print("  Pair snapshots of length 1 or 2 {pairs_small:,}/{pairs:,} ({pairs_total:,} pairs).".format_map(total))
    print("  Matching comparisons {comparisons:,}, singleton forms {forms_one:,}/{forms:,}, singleton classes in ways_anew {ways_one:,}/{ways:,}.".format_map(total))
    print("  Nonempty signatures {signatures_nonempty:,}/{signatures:,}, fresh_fits {fresh_fits:,}, substitutions {substitution:,} ({substitution_parts:,} parts).".format_map(total))
    return total


def report(path, pids=None, theorems=False):
    names, workers, grouped = read(path, pids, theorems)
    by_action, combined = defaultdict(Counter), defaultdict(Counter)
    for pid in sorted(names):
        title = f"{path.name} {names[pid]} PID {pid} with {workers[pid]} workers"
        total = describe(title, grouped[pid])
        for mode, row in grouped[pid].items():
            by_action[names[pid], mode].update(row)
            combined[mode].update(row)
    if len(names) > 1:
        total = describe("Combined selected processes", combined)
    return total, by_action


def compare(a, b):
    for group in sorted(a.keys() | b.keys()):
        left, right = a.get(group, Counter()), b.get(group, Counter())
        changes = [f"{k} {left[k]} -> {right[k]}" for k in COLUMNS
                   if not k.endswith("_ns") and k != "mark_capacity" and left[k] != right[k]]
        insist(not changes, f"workload changed in {group}, {', '.join(changes)}")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--compare", type=Path)
    p.add_argument("--pid", type=int, nargs="+")
    p.add_argument("--other-pid", type=int, nargs="+")
    p.add_argument("--theorems", action="store_true", help="only Bazel simplify and resolve theorem actions")
    args = p.parse_args()
    print("Each percentage is inclusive phase time divided by Search::run time. Do not add percentages.")
    print("Read time covers misses only. Named focus rows duplicate work. Workers and nested runs can overlap.")
    try:
        first, before = report(args.log, args.pid, args.theorems)
        if args.compare:
            second, after = report(args.compare, args.other_pid, args.theorems)
            compare(before, after)
            print("\nMatching operation counts by action and bucket, excluding capacity.")
            for k in ("mark_capacity", "run_ns", *(name + "_ns" for name in PHASES)):
                print(f"  {k:15} {first[k]:15,} -> {second[k]:15,}   {pct(second[k] - first[k], first[k])}")
    except (ValueError, OSError) as error:
        p.error(str(error))


if __name__ == "__main__":
    main()
