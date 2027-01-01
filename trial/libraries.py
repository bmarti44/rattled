# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Reads changed paths of rattle/logic, and writes the libraries that they belong to as their antt-project.json names them."""
import json
import sys
from pathlib import Path

found = set()
for line in sys.stdin.read().split():
    path = Path(line)
    if path.suffix != ".antt":
        continue
    project = next(folder / "antt-project.json" for folder in path.parents if (folder / "antt-project.json").exists())
    name = json.loads(project.read_text())["name"]
    if not name.endswith("Tests"):
        found.add(name)
if not found:
    sys.exit("no library changed")
print(json.dumps(sorted(found)))
