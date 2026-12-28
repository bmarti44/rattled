#!/usr/bin/env python3
"""TRIAL. Does a crate's final statement, or what its theorem step exports, reach a definition that a record keeps?

    reach.py CRATE...    such as //library/core

A record keeps what lies in `crate.needs` and `crate.given`. This proves the crate, prints each checked file and follows all
that is mentioned. The body behind a seal counts only once something reached opens the seal.
"""

import collections
import re
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
NAME = re.compile(r'"((?:[^"\\]|\\.)*)"')
START = re.compile(r'^(sealed |symbol |record |data |axiom )?"((?:[^"\\]|\\.)*)"(?: \{[^}]*\})?\s*(.)')
SYMBOL = re.compile(r'\(sym "((?:[^"\\]|\\.)*)"')
KEPT = ("needs", "given")
ANTT = None


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


def kind(module):
    module = re.sub(r"\.(piece'|long).*", "", module)
    found = re.search(r"crate-([a-z_]+)", module)
    return found[1] if found else "other"


def read(job):
    step, file = job
    items, now, module = {}, None, None
    child = subprocess.Popen([ANTT, "print", str(file)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    for line in child.stdout:
        if line.startswith("--"):
            if line.startswith("--@ module "):
                module = line.split()[2]
            continue
        found = START.match(line)
        if found:
            word, name, sign = (found[1] or "def ").strip(), found[2], found[3]
            now = items.setdefault(name, {"kind": word, "type": set(), "body": set(), "opens": set()})
            if word != "def":
                now["kind"] = word
            part = "body" if sign == "=" else "type"
        if now is None:
            continue
        text = line[found.end() :] if found else line
        now[part].update(NAME.findall(text))
        now["opens"].update(SYMBOL.findall(text))
    return step, file.name, module, child.wait(), items


def closure(items, roots):
    """`roots` are names, each from another name. Gives each reached item with the one that led to it."""
    reached, todo, opened, waiting = {}, list(roots), set(), collections.defaultdict(set)
    while todo:
        name, by = todo.pop()
        if name in reached or name not in items:
            continue
        reached[name] = by
        it = items[name]
        mentioned = it["type"] | it["body"]
        if it["kind"] == "sealed":
            hidden = {each for each in mentioned if each.endswith(".@unfolding")}
            mentioned = mentioned - hidden
            for symbol in it["opens"]:
                if symbol in opened:
                    todo.extend((each, name) for each in hidden)
                waiting[symbol] |= hidden
        else:
            for symbol in it["opens"] - opened:
                opened.add(symbol)
                todo.extend((each, name) for each in waiting[symbol])
        todo.extend((each, name) for each in mentioned if each not in reached)
    return reached


def tell(title, items, roots):
    reached = closure(items, roots)
    rows = collections.Counter((items[it]["step"], kind(items[it]["module"])) for it in reached)
    print(f"REACH {title}: {len(roots)} mentions at the start, {len(reached)} of {len(items)} items; {rows.most_common(14)}")
    kept = [it for it in reached if items[it]["step"] == "theorem" and kind(items[it]["module"]) in KEPT]
    print(f"REACH {title}: {len(kept)} of needs and given", flush=True)
    entered = [it for it in kept if reached[it] not in kept]
    endings = collections.Counter(re.sub(r".*?(-[a-z_]+)?(\.@.*)?$", r"\1\2", it)[:40] for it in entered)
    print("  entered at:", endings.most_common(20))
    for name in entered[:12]:
        path, now = [], name
        while now in reached and len(path) < 9:
            path.append(f"{now[-110:]} [{items[now]['kind']}]")
            now = reached[now]
        print("  ", " <- ".join(path), "<-", now[-80:])


def crate(target):
    name = target.rpartition("/")[2]
    bazel("build", "--noshow_progress", target)
    folder = RATTLE / "bazel-bin" / target.removeprefix("//")
    items = {}
    jobs = []
    for step in ("contracts", "theorem"):
        jobs += [(step, it) for it in Path(folder / f"{name}.{step}.cache").resolve().rglob("*.oantt")]
    with Pool(4) as pool:
        for step, file, module, status, its in pool.imap_unordered(read, jobs):
            if status:
                print("not printed:", file)
            for each, it in its.items():
                it.update(step=step, module=module or file)
                items.setdefault(each, it)
    print(f"== {name}: {len(jobs)} files, {len(items)} items")
    own = [it for it in items if items[it]["step"] == "theorem"]
    final = [it for it in own if kind(items[it]["module"]) == "gathered" and re.search(r"[./]theorem$", it)]
    print("final:", final)
    tell(f"{name}, the final statement", items, [(to, "the statement") for it in final for to in items[it]["type"]])
    theorems = [it for it in own if kind(items[it]["module"]) == "theorems" and ".@" not in it]
    tell(f"{name}, the statements in crate.theorems", items, [(to, it) for it in theorems for to in items[it]["type"]])
    words = set(re.findall(rb"[A-Za-z][!-~\x80-\xff]{5,}", Path(folder / f"{name}.theorem").read_bytes()))
    there = [it for it in own if it.encode() in words]
    print("in the result:", collections.Counter(kind(items[it]["module"]) for it in there).most_common(12))


def main():
    global ANTT
    options = ["--@rules_rust//rust/toolchain/channel=nightly"]
    root = Path(bazel("info", "execution_root").strip())
    bazel("build", "--noshow_progress", *options, "@antt_src//:antt")
    copy = Path("tool-antt").resolve()
    made = root / bazel("cquery", *options, "--output=files", "@antt_src//:antt").split()[0]
    subprocess.run(["cp", "-L", "--no-preserve=mode", str(made), str(copy)], check=True)
    copy.chmod(0o755)
    ANTT = str(copy)
    for target in sys.argv[1:]:
        crate(target)


main()
