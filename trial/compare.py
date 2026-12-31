#!/usr/bin/env python3
"""A trial. compare.py FOLDER: whether the machines' compilers wrote the same bytes. FOLDER has PART-MACHINE/{calls,other}.json."""

import collections
import json
import os
import re
import sys
from pathlib import Path

root, wrong, lines = Path(sys.argv[1]), [], []
LEAST = int(os.environ.get("TRIAL_LEAST", "100"))


def tell(line=""):
    lines.append(line)
    print(line, flush=True)


def read(name):
    if not (file := root / name).is_file():
        wrong.append(f"{name} is missing")
        return None
    return json.loads(file.read_text())


def key(call, pairs=()):
    """The same call on another machine or in another folder has the same command line, but for the folder."""
    text = json.dumps([call["cwd"], call["argv"]])
    for here, there in pairs:
        text = text.replace(here, there)
    return text


def compare(what, one, two, pairs=(), field="sha"):
    if not one or not two:
        return
    a, b = ({key(c, p): c for c in it["calls"]} for it, p in ((one, ()), (two, pairs)))
    both = a.keys() & b.keys()
    tell(f"\n### {what}")
    tell(f"{len(a)} and {len(b)} calls, {len(both)} with the same command line and folder")
    if len(both) < LEAST:
        wrong.append(f"{what}: only {len(both)} calls could be compared")
    for only, its in (("first", a.keys() - both), ("second", b.keys() - both)):
        if its:
            tell(f"- only in the {only}: {len(its)}, as {sorted((a | b)[k]['name'] for k in its)[:6]}")
    same, differ = collections.Counter(), []
    for k in sorted(both):
        x, y = a[k]["files"], b[k]["files"]
        names = {os.path.basename(f): f for f in x}, {os.path.basename(f): f for f in y}
        if names[0].keys() != names[1].keys():
            differ.append((a[k]["name"], "other files", sorted(names[0].keys() ^ names[1].keys()), [], 0))
        for name in names[0].keys() & names[1].keys():
            m, n = x[names[0][name]], y[names[1][name]]
            if m["sha"] == n[field]:
                same[m["kind"]] += 1
                continue
            parts = sorted(p for p in {**m.get("parts", {}), **n.get("parts", {})} if m.get("parts", {}).get(p) != n.get("parts", {}).get(p))
            differ.append((a[k]["name"], m["kind"], parts, n["paths"][2][:2], n["size"] - m["size"]))
    kinds = collections.Counter(it[1] for it in differ)
    tell(f"- **{sum(same.values())} files have the same bytes**, by kind {dict(same)}")
    tell(f"- **{len(differ)} files differ**, by kind {dict(kinds)}")
    where = collections.Counter(re.sub(r"[0-9a-z]{12,}|\.\d+", "#", part) for it in differ for part in it[2])
    if where:
        tell(f"- parts that differ, with the number of files: {dict(where.most_common(14))}")
    for name, kind, parts, paths, size in sorted(differ, key=lambda it: (it[1] == "d", it[1], it[0]))[:25]:
        tell(f"  - {name} ({kind}, {size:+} bytes): {parts[:4]}{' and more' if len(parts) > 4 else ''} {paths}")
    return differ


def machines(what, one, two):
    if not one or not two:
        return
    tell(f"\n### The two machines for {what}")
    tell(f"- processors: {one['processor']} | {two['processor']}")
    if not one["processor"] or not two["processor"]:
        wrong.append(f"{what}: nobody knows which processors these are")
    elif one["processor"] == two["processor"]:
        tell("- **Both have the same type of processor, so this does NOT show that the bytes are equal on different ones.**")
    else:
        only = sorted({*one["flags"]} ^ {*two["flags"]})
        tell(f"- They are of different types, so equal bytes above hold across these two. Features that only one has: {len(only)}, as {only[:12]}")
    tell(f"- C compiler, linker and C library: {'the same packages' if one['system'] == two['system'] else 'DIFFERENT packages'}")
    names = [{}, {}]
    for its, found in ((one, names[0]), (two, names[1])):
        for call in its["calls"]:
            for name, value in call["env"].items():
                found.setdefault(name, set()).add(value)
    unlike = sorted(n for n in names[0].keys() | names[1].keys() if names[0].get(n) != names[1].get(n))
    tell(f"- variables that a call gets: {len(names[0])}. These differ between the machines, so a name mustn't have them: {unlike}")


def sizes(what, it):
    if not it:
        return
    tell(f"\n### What would be kept of {what}")
    tell("- as it is: " + ", ".join(f"{kind} {size / 1e9:.2f} GB" for kind, size in sorted(it["sizes"].items(), key=lambda x: -x[1])))
    for how, (size, seconds) in it.get("packed", {}).items():
        tell(f"- packed, {how}: {size / 1e9:.2f} GB in {seconds:.0f} s")


parts = {part: [read(f"{part}-{machine}/calls.json") for machine in (1, 2)] for part in ("programs", "checks")}
for part, (one, two) in parts.items():
    compare(f"{part}: two machines, the same folder", one, two)
    machines(part, one, two)
types = {it["processor"] for its in parts.values() for it in its if it}
tell(f"\nOf the {sum(it is not None for its in parts.values() for it in its)} machines: {len(types)} type(s) of processor, {sorted(types)}")
if other := read("programs-2/other.json"):
    here = parts["programs"][1]
    pairs = [tuple(it) for it in json.loads((root / "programs-2/pairs.json").read_text())]
    compare("programs: one machine, another folder", here, other, pairs)
    compare("the same, after the other folder's name is replaced in the files", here, other, pairs, "as")
    found = collections.Counter()
    for call in other["calls"]:
        for made in call["files"].values():
            for start in {re.sub(r"/[0-9a-f]{16}(?=/|$)", "/#", "/".join(p.split("/")[:7])) for p in made["paths"][2]}:
                found[start] += 1
    tell("- paths in the files of the other folder's build, by their beginning, with the number of files:")
    for start, count in found.most_common(25):
        tell(f"  - {count} {start}")
for part, its in parts.items():
    sizes(part, next((it for it in its if it and "packed" in it), None))
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    Path(summary).write_text("\n".join(lines) + "\n")
for it in wrong:
    print(f"::error::{it}")
sys.exit(bool(wrong))
