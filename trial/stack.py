#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""stack.py OUT ROOT PROGRAM LIBRARY AQUERY: runs the contracts of `std` once, as Bazel would, with trial/stack.c in the process, which says how
much of the main thread's stack was used. trial/keep.c is in the same library and keeps all memory if the step crashes. The words come from
Bazel's answer AQUERY. The last line begins with STACK. The status is 0 only if the step ended well, wrote its result and gave the numbers."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

out, root, program, library, aquery = map(Path, sys.argv[1:])
found = [it["arguments"] for it in json.loads(aquery.read_text())["actions"] if it["mnemonic"] == "RattleContracts"]
assert len(found) == 1, len(found)
words = found[0]
result = out / "step" / "std.contracts"
(out / "step" / "std.contracts.cache").mkdir(parents=True)
words[0] = str(program)
words[words.index("--output") + 1] = str(result)
words[words.index("--threads") + 1] = "3"
own = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "DYLD_INSERT_LIBRARIES": str(library), "STACK_AT": str(out / "stack.txt"), "KEEP_AT": str(out / "core")}
began = time.time()
with open(out / "step.log", "wb") as log:
    status = subprocess.run(words, cwd=root, env=own, stdout=log, stderr=subprocess.STDOUT).returncode
print(f"the step's status is {status} after {time.time() - began:.0f} s")
if status:
    print((out / "step.log").read_text(errors="replace")[-3000:])
said = (out / "stack.txt").read_text() if (out / "stack.txt").exists() else ""
print(said, end="")
parts = re.findall(r"has (\d+) KiB: ([\d.]+) KiB in use at most, then (\d+) KiB", said)
good = status == 0 and result.exists() and len(parts) == 2 and all(int(free) for _, _, free in parts)
print("STACK", f"the main thread used at most {parts[1][1]} of {parts[1][0]} KiB, and C's functions there {parts[0][1]} of {parts[0][0]} KiB" if good else "NOT MEASURED", f"in the step, status {status}")
sys.exit(not good)
