#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""walk.py FILES.ZIP SIMPLIFY.ZIP: do the goals and contracts of this run reach a definition that the commits change, over any
number of steps?

The files are what the jobs `files` and `simplify` each keep of both compilers in modules.zip: every module that they compared,
the small crates' proofs, and the logics. All are walked together, once with what A wrote and once with what B wrote. The walk
starts at all that stands in a module of goals or contracts, and goes from each name to all names in its statement AND its
body, so it finds too much rather than too little: proofs count as well.

Several crates have modules of one name with other contents. So each name is looked up as the module means it in which it
stands: first in that module's own folder and in the logic that its step was given, and then in the one other folder that has
such a module.

It ends with 1 if a name is found nowhere or in several folders, if a crate of the run has no goals or contracts, if one of
the two controls is wrong, or if any way leads into the module of evidence, which only proofs may need. Every other changed
definition that is reached is listed with its way. Whether that one was proved equal to the old is for a reader to say."""

import json
import re
import sys
import zipfile
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reaches

ROOT = re.compile(r"-crate-goals|-contracts(-|$|\.)|-crate-contracts")
EVIDENCE = "RattleChecker.Generics.Evidence"
CONTROLS = {"RattleDescriptions.Linking.Finding.inherited_index": True, EVIDENCE + ".relaxed_by": False}


# ---- Where a module is


def places(folders):
    """module -> the folders of steps that have it. The logics aren't among them."""
    out = defaultdict(list)
    for folder, it in folders.items():
        if not folder.endswith(".logic"):
            for module in it["modules"]:
                out[module].append(folder)
    return out


def place(folders, where, folder, module):
    """The folders in which a module may lie that one in `folder` names. Only if there's one is it clear. Each step writes its
    own slices of other crates, whose names end alike, so those of another step are never meant."""
    near = [it for it in (folder, folders[folder]["logic"]) if it in folders and module in folders[it]["modules"]]
    return near or ([] if module.endswith("-'-'") else where.get(module, []))


class World:
    """All modules of one compiler. A module is (folder, name)."""

    def __init__(self, folders, read):
        self.folders, self.read, self.where = folders, read, places(folders)
        self.tables, self.parsed, self.found = {}, {}, {}

    def digest(self, at):
        return self.folders[at[0]]["modules"][at[1]]

    def table(self, at):
        """The names of other modules that stand in this one, its own, and the modules that it imports"""
        digest = self.digest(at)
        if digest not in self.tables:
            data = self.read(digest)
            it, head = reaches.Module(data), data.partition(b"\n--@ body ")[0].decode()
            others = it.outside()
            self.tables[digest] = others, frozenset(map(hash, set(it.names) - others)), re.findall(r"(?m)^--@ import (\S+)", head)
        return self.tables[digest]

    def owner(self, folder, name):
        """The module that has this name, as one in `folder` means it, or None"""
        module = name
        while module := module.rpartition(".")[0]:
            if (folder, module) not in self.found:
                self.found[folder, module] = place(self.folders, self.where, folder, module)
            if near := self.found[folder, module]:
                # A library's top module has a name that all its others begin with, so the place alone says too little.
                at = near[0], module
                return at if len(near) == 1 and hash(name) in self.table(at)[1] else None
        return None

    def items(self, at):
        """item -> all names in it, and each part's item"""
        digest = self.digest(at)
        if digest not in self.parsed:
            its = reaches.Module(self.read(digest)).items()
            self.parsed[digest] = {n: frozenset(i[3]) for n, i in its.items()}, {part: n for n, i in its.items() for part in i[1]}
        return self.parsed[digest]


# ---- The walk


def walk(world, roots, targets):
    """(module, item) -> what it was reached from, and the names that are nowhere, with each import that is. Modules from which
    no target can be reached are left out: nothing in them leads there. In a module of goals or contracts everything counts, so
    its table of names is enough."""
    behind, seen, todo, unknown = defaultdict(set), set(roots), list(roots), {}
    while todo:
        at = todo.pop()
        for module in world.table(at)[2]:
            if not module.startswith("Prim") and len(place(world.folders, world.where, at[0], module)) != 1:
                unknown.setdefault(module, at)
        for name in world.table(at)[0]:
            if name.startswith("Prim."):  # antt builds these in
                continue
            to = world.owner(at[0], name)
            if to is None:
                unknown.setdefault(name, at)
                continue
            behind[to].add(at)
            if to not in seen:
                seen.add(to)
                todo.append(to)
    cone, todo = set(), [it for it in targets if it in seen]
    while todo:
        at = todo.pop()
        if at not in cone:
            cone.add(at)
            todo += behind[at]
    came, first = {}, set(roots) & cone
    todo = deque((at, None) for at in sorted(first))
    while todo:
        at, item = todo.popleft()
        came.setdefault((at, item), None)
        for name in sorted(world.table(at)[0] if item is None else world.items(at)[0][item]):
            to = None if name.startswith("Prim.") else world.owner(at[0], name)
            if name.startswith("Prim.") or (to and (to not in cone or to in first)):
                continue
            part = to and world.items(to)[1].get(name)
            if part is None:
                unknown.setdefault(name, at)
            elif (to, part) not in came:
                came[to, part] = at, item
                todo.append((to, part))
    return came, unknown, len(seen), len(cone)


def way(came, node):
    out = []
    while node:
        (folder, module), item = node
        out.append(item or f"[{folder}/{module}]")
        node = came[node]
    return " > ".join(out[::-1])


def changed(before, after):
    """name -> how it differs, between two versions of a module or None"""
    a, b = (reaches.Module(it).items() if it else {} for it in (before, after))
    out = {}
    for name in a.keys() | b.keys():
        if name not in a or name not in b:
            out[name] = "new" if name in b else "only before"
        elif a[name][4] != b[name][4]:
            typed = 1 in (a[name][0], b[name][0]) or 2 in (a[name][0], b[name][0])
            out[name] = (
                "another type"
                if typed
                else "another body"
                if reaches.statement(a[name]) == reaches.statement(b[name])
                else "another statement"
            )
    return out


def changes(one, two):
    """(logic, module) -> name -> how it differs, for the two compilers' logics"""
    logics = [{folder for folder in world.folders if folder.endswith(".logic")} for world in (one, two)]
    if logics[0] != logics[1] or not logics[0]:
        raise ValueError("other logics", logics)
    out, known = {}, {}
    for folder in sorted(logics[0]):
        a, b = (world.folders[folder]["modules"] for world in (one, two))
        for module in sorted(a.keys() | b.keys()):
            pair = a.get(module), b.get(module)
            if pair[0] != pair[1]:
                if pair not in known:
                    known[pair] = changed(pair[0] and one.read(pair[0]), pair[1] and two.read(pair[1]))
                if known[pair]:
                    out[folder, module] = known[pair]
    return out


def report(index, read):
    """Prints all that it finds. Returns what may not be, and the changed definitions that are reached, for a reader."""
    worlds = {arm: World(index[arm], read) for arm in "AB"}
    diff, bad, hits = changes(worlds["A"], worlds["B"]), [], {}
    names = {name: how for it in diff.values() for name, how in it.items()}
    print(len(names), "changed names in", len({module for _, module in diff}), "modules", flush=True)
    if not names:
        bad.append("no change")
    for arm, world in worlds.items():
        roots = sorted(
            (folder, module)
            for folder, it in world.folders.items()
            if not folder.endswith(".logic")
            for module in it["modules"]
            if ROOT.search(module)
        )
        for label in index["labels"]:
            stem, crate = label[2:].replace(":", "/"), label.split(":")[1]
            for word in ("crate-goals", "contracts"):
                if not any(
                    folder.startswith(stem + ".") and re.match(rf"Rattle-{re.escape(crate)}-{word}(-|\.|$)", module)
                    for folder, module in roots
                ):
                    bad.append(f"{arm}: {label} has no {word}")
        logics = [folder for folder in world.folders if folder.endswith(".logic")]
        targets = set(diff) | {(folder, name.rpartition(".")[0]) for name in CONTROLS for folder in logics}
        came, unknown, seen, cone = walk(world, roots, targets)
        print(
            f"== {arm}: {len(roots)} modules of goals and contracts, {seen} reached, "
            f"{cone} of them lead to a changed one, {len(came)} names reached there",
            flush=True,
        )
        reached = {}
        for node in came:
            (folder, module), item = node
            if folder.endswith(".logic") and item:
                reached.setdefault(item, node)
                if module == EVIDENCE:
                    bad.append(f"{arm}: a way into the evidence: {way(came, node)}")
        bad += [f"{arm}: {name} is in no place, or in several, from {at[0]}/{at[1]}" for name, at in sorted(unknown.items())]
        for name, wanted in CONTROLS.items():
            module = name.rpartition(".")[0]
            has = any(module in world.folders[it]["modules"] and name in world.items((it, module))[1] for it in logics)
            print("  ", name, "asked for |", "REACHED: " + way(came, reached[name]) if name in reached else "not reached")
            if (name in reached) != wanted or not has:
                bad.append(f"{arm}: the control {name} should be {'reached' if wanted else 'there and not reached'}")
        for name, how in sorted(names.items()):
            if name in reached:
                hits.setdefault(name, f"{how} | {arm}: {way(came, reached[name])}")
            print("  ", name, how, "|", "REACHED: " + way(came, reached[name]) if name in reached else "not reached")
    return bad, hits


def joined(indexes):
    """One index for all. A folder that two jobs made has to be the same."""
    out = {"labels": [label for it in indexes for label in it["labels"]], "A": {}, "B": {}}
    for index in indexes:
        for arm in "AB":
            for folder, it in index[arm].items():
                if out[arm].setdefault(folder, it) != it:
                    raise ValueError("two jobs made other files", arm, folder)
    return out


def main(*files):
    zips = [zipfile.ZipFile(it) for it in files]
    where = {name: it for it in zips for name in it.namelist()}
    bad, hits = report(joined([json.loads(it.read("index.json")) for it in zips]), lambda digest: where[digest].read(digest))
    for it in zips:
        it.close()
    print(
        "TO BE LOOKED AT:" if hits else "no goal and no contract reaches a changed definition",
        *[f"{n} {h}" for n, h in hits.items()],
        sep="\n   ",
    )
    print("WRONG:" if bad else "complete, and both controls are right", *bad[:200], sep="\n   ")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
