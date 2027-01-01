#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""lists.py CONTROL FAULTY: prints the list of libraries in two compilers, and fails unless just RattleTarget's line differs."""

import re
import sys
from pathlib import Path

LINES = re.compile(rb"(?:[A-Za-z]\w* [0-9a-f]{64}(?: [\w./-]+)+\n){5,}")


def lines(path):
    found = LINES.findall(Path(path).read_bytes())
    if len(found) != 1:
        sys.exit(f"error: {path} has {len(found)} lists")
    return found[0].decode().splitlines()


control, faulty = (lines(path) for path in sys.argv[1:])
for name, its in (("control", control), ("faulty", faulty)):
    print(f"{name}: {len(its)} libraries, the last ones {' '.join(line.split()[0] for line in its[-3:])}")
lost = [line for line in control if line not in faulty]
print("lost:", *lost)
if [line for line in control if line in faulty] != faulty or [line.split()[0] for line in lost] != ["RattleTarget"]:
    sys.exit("error: that isn't the fault that was planted")
