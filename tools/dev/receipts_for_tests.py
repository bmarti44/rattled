# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Writes the receipts that checked.sh leaves, for tests that stand in for Bazel. check_kept.py looks at real ones."""

import hashlib
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import receipts

NUMBERS = itertools.count()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def leave(rattle, what, step, key="", data=b"proof", *, files=None, configuration="k8-opt", number=""):
    """A step that was made also began, unless `number` says which receipt of a beginning is its own. Returns that number.

    `data` is the archive, or without a key the step's file. `files` has what the step left at each path, if it is another."""
    folder = rattle / receipts.BEGUN
    folder.mkdir(parents=True, exist_ok=True)
    if what == "made" and not number:
        number = leave(rattle, "began", step, key, configuration=configuration)
    number = number or f"{next(NUMBERS):08}"
    outputs = {step: data} if files is None else files
    lines = [f"bazel-out/{configuration}/bin", step, key or "-", sha(data) if key and what != "began" else "-"]
    lines += [f"{sha(content) if what == 'made' else '-'}  {path}" for path, content in outputs.items()]
    file = folder / f"{number}.{what}"
    if file.exists():
        raise ValueError(f"two receipts {file.name}")
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return number


def forget(rattle):
    """As if no step had left one."""
    for file in (rattle / receipts.BEGUN).iterdir():
        file.unlink()
