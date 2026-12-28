#!/usr/bin/env python3
"""TRIAL. Which of the items in core's proof does a statement reach that another step reads, and what do the kernels cost.

A kept proof is only a suggestion if no such statement or open definition mentions its item, directly or not. All else would
be made anew. This proves //library/core, prints each checked file, follows what the items mention, and has antt-core check
the same files with the kernel that a step uses.
"""

import collections
import json
import re
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
OUT = Path("out").resolve()
STEPS = ("contracts", "theorem")
NAME = re.compile(r'"((?:[^"\\]|\\.)*)"')
START = re.compile(r'^(sealed |symbol |record |data |axiom )?"((?:[^"\\]|\\.)*)"(?: \{[^}]*\})?\s*(.)')
SYMBOL = re.compile(r'\(sym "((?:[^"\\]|\\.)*)"')
ANTT = None


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def kind(module):
    module = re.sub(r"\.(piece'|long).*", "", module)
    return re.sub(r"(crate-(?:proofs|specs))[-.].*", r"\1", module)


def read(job):
    """The items of a file: for each its kind, and what its type, its body and all of it take in bytes, and mention."""
    step, file = job
    items, now = {}, None
    child = subprocess.Popen([ANTT, "print", str(file)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    module = None
    for line in child.stdout:
        if line.startswith("--"):
            if line.startswith("--@ module "):
                module = line.split()[2]
            continue
        found = START.match(line)
        if found:
            word, name, sign = (found[1] or "def ").strip(), found[2], found[3]
            now = items.setdefault(name, {"kind": word, "bytes": 0, "type": set(), "body": set(), "opens": set()})
            if word != "def":
                now["kind"] = word
            part = "body" if sign == "=" else "type"
        if now is None:
            continue
        now["bytes"] += len(line)
        text = line[found.end() :] if found else line
        now[part].update(NAME.findall(text))
        now["opens"].update(SYMBOL.findall(text))
    if child.wait():
        print("not printed:", file.name, flush=True)
    return step, file.name, module, file.stat().st_size, items


def closure(items, roots):
    """All that the roots mention, directly or not. The body behind a seal counts only if something reached opens the seal."""
    reached, todo, opened = set(), [it for it in roots if it in items], set()
    waiting = collections.defaultdict(set)
    while todo:
        name = todo.pop()
        if name in reached:
            continue
        reached.add(name)
        it = items[name]
        mentioned = set(it["type"]) | set(it["body"])
        if it["kind"] == "sealed":
            hidden = {each for each in mentioned if each.endswith(".@unfolding")}
            mentioned -= hidden
            for symbol in it["opens"]:
                if symbol in opened:
                    todo.extend(hidden)
                waiting[symbol] |= hidden
        else:
            for symbol in it["opens"] - opened:
                opened.add(symbol)
                todo.extend(waiting[symbol])
        todo.extend(each for each in mentioned if each in items and each not in reached)
    return reached


def table(title, items, reached):
    print(f"== {title}: {len(reached)} of {len(items)} items are reached")
    rows = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for name, it in items.items():
        if it["kind"] == "symbol":
            continue
        row, body = rows[it["step"], kind(it["module"])], it["kind"] == "sealed" or name.endswith(".@unfolding")
        row[0] += 1
        row[1] += it["bytes"]
        row[2] += name in reached
        row[3] += it["bytes"] * (name in reached)
        row[4] += body
        row[5] += it["bytes"] * (body and name not in reached)
    print(f"{'step and kind of module':52} {'items':>7} {'MB':>7} {'reached':>8} {'MB':>7} {'sealed':>7} {'MB sealed, not reached':>23}")
    for (step, of), row in sorted(rows.items(), key=lambda it: -it[1][1])[:40]:
        print(f"{step + ' ' + of:52} {row[0]:7} {row[1] / 1e6:7.1f} {row[2]:8} {row[3] / 1e6:7.1f} {row[4]:7} {row[5] / 1e6:23.1f}")
    for step in STEPS:
        total = [sum(row[i] for (its, _), row in rows.items() if its == step) for i in range(6)]
        print(f"{step}, all: {total[0]} items, {total[1] / 1e6:.1f} MB; reached {total[2]}, {total[3] / 1e6:.1f} MB; sealed and not reached {total[5] / 1e6:.1f} MB", flush=True)


def kernel(core, title, threads, folders):
    words = ["/usr/bin/time", "-f", "%e s, processor %U + %S s, %M KiB", str(core), "--kernel", "new", "-j", str(threads)]
    words += ["--step-limit", "400000000000", "--memory-limit", "256GiB", "--arena-nodes", "4000000000"]
    words += ["--allow-native-ext", "nat,char,string", "--allow-axioms", "Prim.Axiom.ac,Prim.Axiom.lem", "--hashes", *map(str, folders)]
    done = subprocess.run(words, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", check=False)
    print(f"-- antt-core, {title}, {threads} threads: status {done.returncode}")
    print(done.stderr[-700:], flush=True)


def main():
    global ANTT
    OUT.mkdir(exist_ok=True)
    began = time.monotonic()
    bazel("build", "--noshow_progress", "//library/core", "//bazel:checked_linux_logic")
    print(f"core is proved after {time.monotonic() - began:.0f} s", flush=True)
    options = ["--@rules_rust//rust/toolchain/channel=nightly"]
    made = RATTLE / "bazel-bin"
    own = {step: Path(made / f"library/core/core.{step}.cache").resolve() for step in STEPS}
    results = {step: Path(made / f"library/core/core.{step}").read_bytes() for step in STEPS}
    logics = [it.resolve() for it in sorted(made.glob("bazel/checked_linux_logic.cache")) + sorted(made.glob("bazel/checked_linux_logic"))]
    logics = [it for it in logics if it.is_dir()][:1]
    print("logic:", [it.name for it in logics], [it.name for it in made.glob("bazel/*logic*")], flush=True)
    root = Path(bazel("info", "execution_root").strip())
    ends = {}
    for tool in ("antt", "antt-core"):
        bazel("build", "--noshow_progress", *options, f"@antt_src//:{tool}")
        ends[tool] = root / bazel("cquery", *options, "--output=files", f"@antt_src//:{tool}").split()[0]
        copy = OUT.parent / f"tool-{tool}"
        subprocess.run(["cp", "-L", "--no-preserve=mode", str(ends[tool]), str(copy)], check=True)
        copy.chmod(0o755)
        ends[tool] = copy
    ANTT = str(ends["antt"])

    jobs = [(step, it) for step in STEPS for it in sorted(own[step].rglob("*.oantt"), key=lambda it: -it.stat().st_size)]
    items = {}
    began = time.monotonic()
    with Pool(3) as pool:
        for step, file, module, _, its in pool.imap_unordered(read, jobs):
            for name, it in its.items():
                it.update(step=step, module=module or file)
                items.setdefault(name, it)
    print(f"{len(jobs)} files are read after {time.monotonic() - began:.0f} s", flush=True)

    # Which names do the steps' results hold? All that another step reads is in those two files.
    for step, data in results.items():
        words = set(re.findall(rb"[A-Za-z][!-~\x80-\xff]{5,}", data))
        there = {name for name in items if name.encode() in words or name.rsplit(".", 1)[-1].encode() in words}
        modules = collections.Counter(kind(items[it]["module"]) for it in there)
        print(f"core.{step} has {len(data) / 1e6:.1f} MB and {len(there)} of the names: {modules.most_common(12)}", flush=True)

    theorems = [name for name, it in items.items() if "crate-theorems" in it["module"]]
    table("roots: crate-theorems", items, closure(items, theorems))
    # An upper bound: each definition that isn't sealed, and each statement, of the contracts' step.
    contracts = [name for name, it in items.items() if it["step"] == "contracts" and not name.endswith(".@unfolding")]
    table("roots: crate-theorems, and all of the contracts' step but what is sealed", items, closure(items, theorems + contracts))

    for threads in (1, 4):
        kernel(ends["antt-core"], "the logic alone", threads, logics)
        kernel(ends["antt-core"], "the logic and core", threads, [*logics, own["contracts"], own["theorem"]])


main()
