#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial: which steps of the ARM64 jobs have the same command and the same inputs in another job of the same run.

Bazel lists each step with a key of its command and with its inputs, and runs none. From that this makes a key for all that a
step depends on: the key of its command, and for each input its path and, if a step makes it, that step's own key. All lists
are of one checkout, so a source file with the same path is the same file. Two steps with the same key do the same.
"""

import gzip
import hashlib
import json
import mmap
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tests

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/tests.yml"


def varint(data, at):
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, at
        shift += 7


def fields(data, at, end):
    while at < end:
        tag, at = varint(data, at)
        if tag & 7 == 0:
            value, at = varint(data, at)
            yield tag >> 3, value, at
        elif tag & 7 == 2:
            size, at = varint(data, at)
            yield tag >> 3, (at, at + size), at + size
            at += size
        else:
            raise ValueError(f"wire type {tag & 7}")


def numbers(data, value):
    """A repeated number, packed or not."""
    if isinstance(value, int):
        return [value]
    at, end = value
    found = []
    while at < end:
        one, at = varint(data, at)
        found.append(one)
    return found


class Graph:
    def __init__(self, file):
        with open(file, "rb") as opened:
            self.data = data = mmap.mmap(opened.fileno(), 0, access=mmap.ACCESS_READ)
        self.labels, self.sets, self.actions, fragments, artifacts = {}, {}, [], {}, {}
        text = lambda span: data[span[0] : span[1]].decode("utf-8", "replace")
        for kind, span, _ in fields(data, 0, len(data)):
            got = defaultdict(list)
            if kind in (1, 2, 3, 4, 8):
                for number, value, _ in fields(data, *span):
                    got[number].append(value)
            first = lambda number: got[number][0] if got[number] else 0
            if kind == 1:
                artifacts[first(1)] = first(2)
            elif kind == 2:
                inputs, outputs = ([one for value in got[number] for one in numbers(data, value)] for number in (8, 9))
                about = {"key": text(first(3)), "kind": text(first(4)), "target": first(1), "main": first(13), "span": span}
                self.actions.append(about | {"in": inputs, "out": outputs})
            elif kind == 3:
                self.labels[first(1)] = text(first(2))
            elif kind == 4:
                self.sets[first(1)] = tuple([one for value in got[number] for one in numbers(data, value)] for number in (2, 3))
            elif kind == 8:
                fragments[first(1)] = (text(first(2)), first(3))
        names = {}

        def name(at):
            if at not in names:
                label, parent = fragments[at]
                names[at] = f"{name(parent)}/{label}" if parent else label
            return names[at]

        self.paths = {at: name(fragment) for at, fragment in artifacts.items()}
        self.maker = {self.paths[out]: action for action in self.actions for out in action["out"]}
        self.flat, self.keys, self.unmade = {}, {}, set()

    def files(self, at):
        if at not in self.flat:
            below, own = self.sets[at]
            self.flat[at] = frozenset(own).union(*(self.files(one) for one in below))
        return self.flat[at]

    def inputs(self, action):
        return {self.paths[one] for at in action["in"] for one in self.files(at)}

    def of(self, path):
        """The key of a file: its path, and all that goes into it."""
        if path not in self.keys:
            action = self.maker.get(path)
            if action is None:
                if path.startswith("bazel-out/"):
                    self.unmade.add(path)
                self.keys[path] = path
            else:
                self.keys[path] = "being made"  # no step can need itself
                self.keys[path] = f"{path} {self.whole(action)}"
        return self.keys[path]

    def whole(self, action):
        if "whole" not in action:
            all_of_it = [action["key"], *sorted(self.of(path) for path in self.inputs(action))]
            action["whole"] = hashlib.sha256("\n".join(all_of_it).encode()).hexdigest()
        return action["whole"]

    def words(self, action):
        """Its command and what its files of options say."""
        data, found = self.data, []
        for number, value, _ in fields(data, *action["span"]):
            if number == 6:
                found.append(data[value[0] : value[1]].decode("utf-8", "replace"))
            elif number == 12:
                found += [data[it[0] : it[1]].decode("utf-8", "replace") for no, it, _ in fields(data, *value) if no == 2]
        return found


def causes(one, other, path, known):
    """Where the makings of a file in two graphs begin to differ: at a step's command, or at a file that only one has."""
    if path in known:
        return known[path]
    known[path] = frozenset()
    here, there = one.maker.get(path), other.maker.get(path)
    if here is None or there is None:
        found = frozenset() if here is there else frozenset({f"made in only one of the two: {path}"})
    else:
        mine, its = one.inputs(here), other.inputs(there)
        found = {f"input in only one of the two: {it}" for it in mine ^ its}
        if here["key"] != there["key"] and not found:
            found.add(f"command: {here['kind']} {path}")
        for it in mine & its:
            if one.of(it) != other.of(it):
                found |= causes(one, other, it, known)
        found = frozenset(found)
    known[path] = found
    return found


def rows():
    """The targets and options of each ARM64 job, as tests.yml has them."""
    text = WORKFLOW.read_text(encoding="utf-8").partition("\n  arm64:\n")[2].partition("\n    runs-on:")[0]
    for each in text.split("          - target: ")[1:]:
        target, loads = each.split("\n")[0].strip(), re.search(r"loads: (\w+)", each)[1]
        targets = re.findall(r"//\S+", re.sub(r"#.*", "", each.partition("targets:")[2]))
        yield f"arm64-{target}-{loads}", [f"--define=target={target}", f"--define=loads={loads}"], targets


def main():
    graphs = {}
    for name, options, targets in (("tests", [], []), *rows()):
        began = time.monotonic()
        labels = tests.all_targets(targets)
        query, answer = Path(f"{name}.query").resolve(), Path(f"{name}.pb").resolve()
        query.write_text(f"deps(set({' '.join(labels)}))", encoding="utf-8")
        command = ["bazelisk", "aquery", "--noshow_progress", "--keep_going", "--output=proto", "--include_param_files"]
        with open(answer, "wb") as file:
            done = subprocess.run([*command, *options, f"--query_file={query}"], cwd=tests.RATTLE, stdout=file)
        print(name, len(labels), "targets, exit code", done.returncode, answer.stat().st_size >> 20, "MB", flush=True)
        graphs[name] = graph = Graph(answer)
        for action in graph.actions:
            graph.whole(action)
        about = f"{len(graph.actions)} steps, {len(graph.unmade)} generated files without a step"
        print(" ", about, sorted(graph.unmade)[:5], f"{time.monotonic() - began:.0f} s", flush=True)

    out = {"steps": {}, "causes": {}, "words": {}}
    for name, graph in graphs.items():
        found = out["steps"][name] = defaultdict(list)
        for action in graph.actions:
            if action["kind"].startswith(("Rattle", "Antt", "TestRunner", "Rust", "Cargo")):
                found[f"{action['kind']} {graph.labels.get(action['target'])}"].append([graph.paths[action["main"]], action["whole"]])
    for name, graph in graphs.items():
        for other_name, other in graphs.items():
            if name == other_name or name == "tests":
                continue
            known, found = {}, {}
            numbered = out["causes"][f"{name} {other_name}"] = {"causes": [], "steps": found}
            number = {}
            for action in graph.actions:
                path = graph.paths[action["main"]]
                if not action["kind"].startswith(("Rattle", "Antt")) or path not in other.maker:
                    continue
                if action["whole"] == other.maker[path]["whole"]:
                    continue
                why = causes(graph, other, path, known)
                direct = {it for it in graph.inputs(action) & other.inputs(other.maker[path]) if graph.of(it) != other.of(it)}
                found[path] = [sorted(number.setdefault(it, len(number)) for it in why), sorted(direct)[:40]]
            numbered["causes"] = list(number)
            for it in number:
                if it.startswith("command: "):
                    path = it.split(" ", 2)[2]
                    mine, its = graph.words(graph.maker[path]), other.words(other.maker[path])
                    only = [[word[:300] for word in a if word not in set(b)][:20] for a, b in ((mine, its), (its, mine))]
                    out["words"][f"{name} {other_name} {path}"] = only
            print(name, "and", other_name, len(found), "steps of the same name differ, by", len(number), "causes", flush=True)
    with gzip.open("same-steps.json.gz", "wt", encoding="utf-8") as file:
        json.dump(out, file)


if __name__ == "__main__":
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(1 << 29)
    thread = threading.Thread(target=main)
    thread.start()
    thread.join()
    sys.exit(not Path("same-steps.json.gz").exists())
