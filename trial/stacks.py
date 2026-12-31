#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""stacks.py test FOLDER | tables PREFIX RATE EVERY > TABLES | summary FOLDER > JSON

Reads what `walk` wrote: PREFIX.{frames,nodes,samples} of the processor's time, sampled RATE times a second on each processor, and
PREFIX-waits.* of each thread by the clock, once in EVERY milliseconds. Also writes PREFIX.folded.gz, a line for each stack.
summary: what each run in FOLDER took, and by how much sampling changed that.
"""
import collections
import gzip
import json
import re
import sys
from pathlib import Path

PROVING = set("known_logic goals quote derivation drafts descriptions statements proof_terms prover levels logic_hashes validation".split())
LIBRARY = set("alloc core std pool base parallel hash heap".split())
# AnTT's crates that both its parts and the hand-over to the kernel use.
SHARED = set("terms appendvec text bytes formats meter syntax process".split())
ORDER = ["generation", "elaboration", "hand-over to the kernel", "kernel", "AnTT's facade", "the rest of the compiler", "unknown"]


def words(name):
    """The identifiers of a mangled Rust name."""
    out, i = [], 0
    while i < len(name):
        m = re.match(r"(\d+)_?", name[i:])
        if m and int(m[1]) > 0:
            word = name[i + len(m[0]):][:int(m[1])]
            if len(word) == int(m[1]) and re.fullmatch(r"[A-Za-z_]\w*", word):
                out.append(word)
                i += len(m[0]) + len(word)
                continue
        i += 1
    return out


def short(name):
    if name.startswith("_R"):
        name = re.sub(r"Cs[0-9A-Za-z]+_", "", name)
        return "::".join(words(name)[:9])[:140].replace("antt_", "a:", 1)
    return name[:140]


class Stacks:
    def __init__(self, prefix):
        self.names = Path(f"{prefix}.frames").read_text().split("\n")[:-1]
        nodes = [line.split() for line in Path(f"{prefix}.nodes").read_text().split("\n")[:-1]]
        self.parent, self.name = [0] + [int(a) for a, _ in nodes], [None] + [int(b) for _, b in nodes]
        self.samples = [line.split("\t") for line in Path(f"{prefix}.samples").read_text().split("\n")[:-1]]
        self.short = [short(name) for name in self.names]
        self.owns = [self.owner(name) for name in self.names]
        self.part = ["unknown"]
        for parent, name in zip(self.parent[1:], self.name[1:]):
            above, (kind, part) = self.part[parent], self.owns[name]
            keeps = {"library": above != "unknown", "compiler": above == "generation", "shared": above in ORDER[1:5], "own": False}[kind]
            self.part.append(above if keeps else part)

    @staticmethod
    def owner(name):
        """What a function belongs to, and whether what called it says more."""
        found = re.search(r"\d+antt_([a-z]+)", name) if name.startswith("_R") else None
        if found:
            crate = found[1]
            if crate == "judge":
                return "own", "kernel"
            if "7session6kernel" in name or "9antt_text4door" in name:
                return "own", "hand-over to the kernel"
            if crate == "facade":
                return "own", "AnTT's facade"
            return "shared" if crate in SHARED else "own", "elaboration"
        if "::" in name and not name.startswith("_"):
            crate = name.split("::")[0].lstrip("<")
            if crate in PROVING:
                return "own", "generation"
            if crate == "antt":
                return "own", "AnTT's facade"
            return ("library", "unknown") if crate in LIBRARY else ("compiler", "the rest of the compiler")
        return "library", "unknown"

    def path(self, node):
        """The names' numbers from the innermost out."""
        out = []
        while node:
            out.append(self.name[node])
            node = self.parent[node]
        return out

    def site(self, node, most=4):
        """Who waits: the innermost frames that aren't a library's."""
        out = []
        for name in self.path(node):
            if self.owns[name][0] != "library" and (not out or out[-1] != self.short[name]):
                out.append(self.short[name])
                if len(out) == most:
                    break
        return "  <  ".join(out) or "  <  ".join(self.short[name] for name in self.path(node)[:3]) or "?"


def show(title, table, total, most, unit):
    print(f"\n== {title}")
    for name, n in table.most_common(most):
        print(f"{100 * n / max(total, 1):6.2f}% {n * unit:9.2f} s  {name}")


def tables(prefix, rate, every):
    it, unit = Stacks(prefix), 1 / rate
    total = len(it.samples)
    if not total:
        raise SystemExit("error: no sample of the program")
    parts, ends, threads, system, folded = (collections.Counter() for _ in range(5))
    own, below, callers, seconds = (collections.defaultdict(collections.Counter) for _ in range(4))
    for time, _, thread, doing, node, end in it.samples:
        node = int(node)
        part = it.part[node]
        parts[part] += 1
        ends[end] += 1
        threads[thread, part] += 1
        system[part] += doing == "k"
        seconds[int(time) // 5000][part] += 1
        folded[node] += 1
        user = [name for name in it.path(node) if not it.names[name].startswith("[k] ")]
        if user:
            own[part][it.short[user[0]]] += 1
            callers[it.short[user[0]]]["  <  ".join(it.short[name] for name in user[1:6])] += 1
        for name in {it.short[name] for name in user}:
            below[part][name] += 1
    print(f"{total} samples, {total * unit:.0f} s of processor time; stacks {dict(ends)}")
    print("\n== parts: share, seconds, of that in the system")
    present = sorted(parts, key=ORDER.index)
    for part in present:
        print(f"{100 * parts[part] / total:6.2f}% {parts[part] * unit:9.2f} s {system[part] * unit:8.2f} s  {part}")
    for part in present:
        show(f"{part}: own time by function (shares of all)", own[part], total, 45, unit)
        show(f"{part}: time in or below a function (shares of all)", below[part], total, 90, unit)
    print("\n== who calls the functions with the most own time")
    for name, n in sum(own.values(), collections.Counter()).most_common(40):
        print(f"{100 * n / total:6.2f}% {name}")
        for chain, k in callers[name].most_common(4):
            print(f"        {100 * k / n:5.1f}%  {chain}")
    print("\n== threads: seconds by part")
    for thread in sorted({thread for thread, _ in threads}, key=lambda t: -sum(threads[t, part] for part in ORDER)):
        print(f"{thread:>8} " + ", ".join(f"{part} {threads[thread, part] * unit:.1f}" for part in ORDER if threads[thread, part]))
    waits(it, f"{prefix}-waits", every, unit)
    print("\n== processors at work, in pieces of 5 s")
    first = min(seconds, default=0)
    for piece, row in sorted(seconds.items()):
        print(f"{5 * (piece - first):5d} s  {sum(row.values()) * unit / 5:5.2f}  "
              + ", ".join(f"{part} {row[part] * unit / 5:.2f}" for part in ORDER if row[part]))
    with gzip.open(f"{prefix}.folded.gz", "wt", 9) as out:
        for node, n in folded.items():
            out.write(";".join([it.part[node], *(it.short[name] for name in reversed(it.path(node)))]) + f" {n}\n")


def waits(run, prefix, every, unit):
    """What each thread does by the clock while AnTT checks, which is from the first to the last sample in the elaborator."""
    inside = sorted(int(time) for time, _, _, _, node, _ in run.samples if run.part[int(node)] == "elaboration")
    if not inside or not Path(f"{prefix}.samples").exists():
        print("\nno samples by the clock, or none in the elaborator")
        return
    it = Stacks(prefix)
    # (a few calls of the elaborator long before or after don't count)
    begin, end = inside[len(inside) // 1000], inside[-1 - len(inside) // 1000]
    step = every / 1000
    ticks = collections.defaultdict(list)
    sites, by_thread, kinds = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter()
    for time, _, thread, call, node, kind in it.samples:
        if begin <= int(time) <= end:
            running = call == "running"
            ticks[int(time)].append(running)
            site = "runs, or could" if running else ("waits for memory: " if call.startswith("-1") else "") + it.site(int(node))
            by_thread[thread][site] += 1
            if not running:
                kinds[kind] += 1
                sites[site] += 1
    print(f"\n== the check by the clock: {(end - begin) / 1000:.1f} s, {len(ticks)} looks; stacks of waiting threads {dict(kinds)}")
    crowd = collections.Counter(sum(row) for row in ticks.values())
    print("threads that run or could at once: " + ", ".join(f"{n}: {100 * k / len(ticks):.1f}%" for n, k in sorted(crowd.items())))
    show("where threads wait (seconds of all threads; shares of the check's length)", sites, len(ticks), 50, step)
    print("\n== each thread by the clock, in seconds")
    for thread, row in sorted(by_thread.items(), key=lambda item: -item[1]["runs, or could"]):
        print(f"{thread:>8} " + "; ".join(f"{n * step:.1f} {site[:150]}" for site, n in row.most_common(6)))
    # What runs while few do.
    order = sorted(ticks)
    alone, tops, at = collections.defaultdict(collections.Counter), {}, 0
    for time, node in sorted((int(row[0]), int(row[4])) for row in run.samples):
        if not order or not begin <= time <= end:
            continue
        while at + 1 < len(order) and abs(order[at + 1] - time) <= abs(order[at] - time):
            at += 1
        few = sum(ticks[order[at]])
        if few <= 2:
            if node not in tops:
                path = [name for name in reversed(run.path(node)) if run.owns[name][0] != "library"]
                tops[node] = f"{run.part[node]}: " + "  >  ".join(dict.fromkeys(run.short[name] for name in path[:7]))
            alone[max(few, 1)][tops[node]] += 1
    for few, table in sorted(alone.items()):
        show(f"what runs while at most {few} can (from the outermost in; shares of that)", table, sum(table.values()), 30, unit)


def summary(folder):
    out = {}
    for file in sorted(Path(folder).glob("*.usage")):
        clock, user, system, memory, status = file.read_text().splitlines()[-1].split(",")
        row = dict(clock_s=float(clock), cpu_s=round(float(user) + float(system), 2), system_s=float(system), peak_mib=int(memory) // 1024, status=int(status))
        check = re.findall(r"(?m)^antt-time-v1 \d+ check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", file.with_suffix(".log").read_text())
        if len(check) == 1:
            row.update(zip(("workers", "check_us", "declarations", "reused", "elaborator_us", "kernel_us"), map(int, check[0])))
        out[file.stem] = row
    if {"profiled", "ordinary"} <= set(out):
        out["sampling_adds_percent"] = {key: round(100 * (out["profiled"][key] / out["ordinary"][key] - 1), 2)
                                        for key in ("clock_s", "cpu_s", "check_us", "elaborator_us", "kernel_us") if out["ordinary"].get(key)}
    print(json.dumps(out, indent=1))


def test(folder):
    """The program `walk spin`: one thread works 41 calls deep, and one waits as deep. Both tools have to see that."""
    problems = []
    for name, function, least in (("spin", "burn", 100), ("spin-waits", "rest", 20)):
        if not Path(f"{folder}/{name}.samples").exists():
            continue
        it = Stacks(f"{folder}/{name}")
        deep = whole = 0
        for *_, node, end in it.samples:
            depth = sum(function in words(it.names[name]) for name in it.path(int(node)))
            deep += depth >= 41
            whole += depth >= 41 and end == "whole"
        print(f"{name}: {len(it.samples)} samples, {deep} with all calls of {function}, {whole} of those up to the thread's start")
        if deep < least or whole < .95 * deep:
            problems.append(name)
    if problems:
        raise SystemExit(f"error: the stacks of {problems} are wrong")


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "test":
        test(*args)
    elif command == "summary":
        summary(*args)
    else:
        tables(args[0], float(args[1]), float(args[2]))
