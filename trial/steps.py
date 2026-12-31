#!/usr/bin/env python3
"""steps.py PROFILE CASE: says which Rust steps Bazel ran, and fails if there is one that this case shouldn't have."""

import gzip
import json
import re
import sys

profile, case = sys.argv[1:]
with gzip.open(profile) as stream:
    events = json.load(stream)["traceEvents"]
steps = [(it["name"], it["dur"] / 1e6, it["args"]["mnemonic"]) for it in events if it.get("cat") == "action processing"]
rust = [(name, seconds) for name, seconds, mnemonic in steps if mnemonic in ("Rustc", "CargoBuildScriptRun")]
print(f"{case}: Bazel ran {len(steps)} steps, {len(rust)} of them for Rust, which took {sum(it[1] for it in rust):.1f} s:")
for name, seconds in rust:
    print(f"  {seconds:7.1f} s  {name}")
crates = set()
for name, _ in rust:
    found = re.search(r"(?:rlib|bin|proc-macro|lib) (\S+)", name)
    crates.add(found[1] if found else name)
others = sorted(((it[1], it[0], it[2]) for it in steps if it[2] not in ("Rustc", "CargoBuildScriptRun")), reverse=True)
print("The longest of the others:", *(f"  {seconds:7.1f} s  {mnemonic}: {name}" for seconds, name, mnemonic in others[:12]), sep="\n")
wanted = {"taken": {"antt-facade"}, "again": set(), "flipped": {"antt_meter"}, "arm": {"antt-facade"}}.get(case, {"antt-facade"})
if crates != wanted:
    sys.exit(f"error: that isn't just {wanted or 'nothing'}, but {crates}")
