#!/usr/bin/env python3
"""steps.py PROFILE none|some: says which compiler steps Bazel ran in a build, and fails if that isn't what was expected."""

import gzip
import json
import sys

STEPS = {"Rustc", "CargoBuildScriptRun", "CppCompile", "CppArchive"}  # as in tools/ci/kept_antt.py

profile, expected = sys.argv[1:]
with gzip.open(profile) as stream:
    events = json.load(stream)["traceEvents"]
steps = [(it["dur"] / 1e6, it["args"]["mnemonic"], it["name"]) for it in events if it.get("cat") == "action processing"]
found = sorted((it for it in steps if it[1] in STEPS), reverse=True)
print(f"Bazel ran {len(steps)} steps, {len(found)} of them compile something or run what was compiled:")
for seconds, kind, name in found[:15]:
    print(f"  {seconds:7.1f} s  {kind}: {name}")
if bool(found) != {"none": False, "some": True}[expected]:
    sys.exit(f"error: expected {expected}")
