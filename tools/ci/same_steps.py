#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial: which target of the ARM64 jobs needs which steps, and which steps are the same in two of them.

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



def rows():
    """The targets and options of each ARM64 job, as tests.yml has them."""
    text = WORKFLOW.read_text(encoding="utf-8").partition("\n  arm64:\n")[2].partition("\n    runs-on:")[0]
    for each in text.split("          - target: ")[1:]:
        target, loads = each.split("\n")[0].strip(), re.search(r"loads: (\w+)", each)[1]
        targets = re.findall(r"//\S+", re.sub(r"#.*", "", each.partition("targets:")[2]))
        yield f"arm64-{target}-{loads}", [f"--define=target={target}", f"--define=loads={loads}"], targets


def main():
    out = {}
    for name, options, targets in rows():
        labels = tests.all_targets(targets)
        query, answer, graph_file = (Path(f"{name}.{end}").resolve() for end in ("query", "pb", "dot"))
        query.write_text(f"deps(set({' '.join(labels)}))", encoding="utf-8")
        graph_form = ["--output=graph", "--nograph:factored", "--graph:node_limit=-1"]
        for verb, form, file in (("aquery", ["--output=proto", "--include_param_files"], answer), ("cquery", graph_form, graph_file)):
            command = ["bazelisk", verb, "--noshow_progress", "--keep_going", *form, *options, f"--query_file={query}"]
            with open(file, "wb") as opened:
                done = subprocess.run(command, cwd=tests.RATTLE, stdout=opened)
            print(name, verb, len(labels), "targets, exit code", done.returncode, flush=True)
        graph = Graph(answer)
        timed = [it for it in graph.actions if it["kind"].startswith(("Rattle", "Antt", "TestRunner", "Rust", "Cargo"))]
        for at, action in enumerate(timed):
            action["at"] = at
        near = {}

        def nearest(path):
            """The timed steps that a file comes from, through steps that take no time."""
            if path not in near:
                action = graph.maker.get(path)
                near[path] = frozenset()
                if action is not None:
                    near[path] = frozenset([action["at"]]) if "at" in action else needs(action)
            return near[path]

        def needs(action):
            if "needs" not in action:
                action["needs"] = frozenset().union(*(nearest(path) for path in graph.inputs(action)))
            return action["needs"]

        edges = set(re.findall(r'"([^" ]+)[^"]*" -> "([^" ]+)[^"]*"', graph_file.read_text(encoding="utf-8")))
        steps = [[it["kind"], graph.labels.get(it["target"]), graph.paths[it["main"]], graph.whole(it), sorted(needs(it))] for it in timed]
        out[name] = {"targets": sorted(labels), "steps": steps, "edges": sorted(edges)}
        print(" ", len(steps), "timed steps,", len(edges), "edges between targets", flush=True)
    with gzip.open("same-steps.json.gz", "wt", encoding="utf-8") as file:
        json.dump(out, file)


if __name__ == "__main__":
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(1 << 29)
    thread = threading.Thread(target=main)
    thread.start()
    thread.join()
    sys.exit(not Path("same-steps.json.gz").exists())
