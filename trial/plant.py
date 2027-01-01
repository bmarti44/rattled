#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""plant.py FAULT FOLDER: puts one fault into a checkout, for the trial in job.sh. Nothing with a fault leaves the machine."""

import sys
from pathlib import Path

HASHES, LOGIC = "rattle/compiler/proving/logic-hashes/BUILD.bazel", "rattle/bazel/BUILD.bazel"
FLOATS, FOREIGN = '        "//logic/floats": "RattleFloats",\n', '        "//logic/foreign": "RattleForeign",\n'
SWAPPING = '        "//logic/swapping": "RattleSwapping",\n'
CHOSEN = 'actual = select({it.setting: "//targets/%s:target" % it.name for it in TARGETS} | {'
OTHER = 'actual = select({it.setting: "//targets/%s:target" % [o.name for o in TARGETS if o != it][0] for it in TARGETS} | {'
FAULTS = {
    # Each ARM64 target is built with the other one's record.
    "swapped": ("rattle/targets/BUILD.bazel", CHOSEN, OTHER),
    # The line of RattleTarget is lost on its way into the compiler. The logic of a build still has it.
    "lost": (HASHES, 'cmd = "$(location quote.sh) < $< > $@"', "cmd = \"grep -v '^RattleTarget ' $< | $(location quote.sh) > $@\""),
    # It is lost from both.
    "stated": ("rattle/targets/stated.bzl", '{Label("//targets:chosen"): "RattleTarget"}', "{}"),
    # Another library is lost from both, in the middle and at the end.
    "foreign": (LOGIC, FOREIGN, ""),
    "swapping": (LOGIC, SWAPPING, ""),
    "order": (LOGIC, FLOATS + FOREIGN, FOREIGN + FLOATS),
    # Only for macOS: its own libraries never find their place.
    "merge": ("rattle/bazel/logic.bzl", "$1 == last {", '$1 == \\"none\\" {'),
}

fault, folder = sys.argv[1:]
name, old, new = FAULTS[fault]
file = Path(folder) / name
text = file.read_text(encoding="utf-8")
if text.count(old) != 1:
    sys.exit(f"error: {name} has the text {text.count(old)} times")
file.write_text(text.replace(old, new), encoding="utf-8")
print(f"planted `{fault}` in {name}")
