#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A trial: whether two commits have the same steps, with the same keys. keys.py NAME writes one's, keys.py compares."""
import collections, hashlib, json, subprocess, sys
from pathlib import Path

RATTLE = Path("rattle").resolve()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else ".").resolve()


def ran(*words):
    return subprocess.run(words, cwd=RATTLE, check=True, stdout=subprocess.PIPE).stdout


def steps(name, *options):
    sys.path.insert(0, "tools/ci")
    import tests
    rules = tests.all_targets([])
    query = OUT / "query"
    query.write_text(f"deps(set({' '.join(rules)}))")
    found = json.loads(ran("bazelisk", "aquery", "--noshow_progress", "--output=jsonproto", "--include_commandline=false", *options, f"--query_file={query}"))
    pieces = {it["id"]: it for it in found["pathFragments"]}
    known = {}

    def path(number):
        if number not in known:
            it = pieces[number]
            known[number] = (path(it["parentId"]) + "/" if it.get("parentId") else "") + it["label"]
        return known[number]

    paths = {it["id"]: path(it["pathFragmentId"]) for it in found["artifacts"]}
    targets = {it["id"]: it["label"] for it in found["targets"]}
    sets = {it["id"]: it for it in found["depSetOfFiles"]}
    done = {}

    def files(start):
        waiting = [start]
        while waiting:
            it = sets[waiting[-1]]
            if left := [x for x in it.get("transitiveDepSetIds", []) if x not in done]:
                waiting += left
                continue
            words = sorted(paths[x] for x in it.get("directArtifactIds", [])) + [done[x] for x in it.get("transitiveDepSetIds", [])]
            done[waiting.pop()] = hashlib.sha256("\n".join(words).encode()).hexdigest()
        return done[start]

    result = {}
    for it in found["actions"]:
        if outputs := it.get("outputIds"):
            info = sorted((x["key"], x.get("value", "")) for x in it.get("executionInfo", []))
            result[min(paths[x] for x in outputs)] = [it["mnemonic"], targets.get(it.get("targetId"), ""), it["actionKey"], info, [files(x) for x in it.get("inputDepSetIds", [])], len(outputs)]
    print(name, len(rules), "targets,", len(found["actions"]), "steps,", len(result), "with an output", flush=True)
    (OUT / f"{name}.json").write_text(json.dumps({"rules": sorted(rules), "steps": result}))


def compare(one, two):
    a, b = (json.loads((OUT / f"{name}.json").read_text()) for name in (one, two))
    print(f"== {one} and {two}")
    print("targets only in one:", sorted({*a["rules"]} ^ {*b["rules"]}))
    a, b = a["steps"], b["steps"]
    for name, only in ((one, a.keys() - b.keys()), (two, b.keys() - a.keys())):
        table = a if name == one else b
        print(f"steps only in {name}: {len(only)}", collections.Counter((table[x][0], table[x][1]) for x in only).most_common(12))
    both = a.keys() & b.keys()
    print("steps in both:", len(both), "; tests:", sum(a[x][0] == "TestRunner" for x in both))
    for index, what in ((2, "key"), (3, "requirements"), (4, "inputs")):
        differ = sorted(x for x in both if a[x][index] != b[x][index])
        print(f"RESULT with another {what}: {len(differ)}", collections.Counter(a[x][0] for x in differ).most_common(), sorted({a[x][1] for x in differ})[:5])
        for x in differ[:3]:
            print("   ", x, a[x][index], b[x][index])


if sys.argv[1] == "compare":
    compare(*sys.argv[3:])
else:
    steps(sys.argv[1], *sys.argv[3:])
