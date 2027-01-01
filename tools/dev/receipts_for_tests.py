# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a proof step leaves, for tests that stand in for Bazel and checked.sh. check_kept.py looks at real ones."""

import hashlib
import itertools
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/ci"))
import receipts

NUMBERS = itertools.count()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def paths(name):
    """All that a step of this kind leaves, as the rule has it. receipts.py has a list of its own."""
    return [name, *(name + more for more in (".below", ".layouts", ".records") if name.endswith(".contracts"))]


def row(what, name, key="", data=b"proof", *, files=None, configuration="k8-opt", early=False, modules=""):
    """As `receipts.read` gives it. `data` is the archive, and what each of its files holds if `files` doesn't say that."""
    files = files or dict.fromkeys(paths(name), data)
    outputs = {path: sha(content) if what != "began" else "" for path, content in files.items()}
    archive = sha(data) if key and what != "began" else ""
    return receipts.Step(f"{next(NUMBERS):08}", what, f"bazel-out/{configuration}/bin", name, key, archive, outputs, early, modules)


def write(rattle, it, what=""):
    """Its receipt, or another one of the same step."""
    hashes = [it.key, *((it.archive, it.modules) if what != "began" else ("", ""))]
    lines = [f"{digest if what != 'began' and digest else '-'}  {path}" for path, digest in it.outputs.items()]
    file = rattle / receipts.BEGUN / f"{it.id}.{what or it.what}"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("\n".join([it.configuration, it.step, *(digest or "-" for digest in hashes), *lines]) + "\n", encoding="utf-8")


def leave(rattle, what, name, key="", data=b"proof", *, files=None, configuration="k8-opt", kind="record", modules=""):
    """All that the step leaves: its files, its record if it has a key, and its receipts. One that was made also began."""
    it = row(what, name, key, data, files=files, configuration=configuration, modules=modules)
    if key:
        record = rattle / it.place(f"{name}.{kind}")
        shutil.rmtree(record, ignore_errors=True)
        record.mkdir(parents=True)  # Bazel makes it before the step runs, and leaves it there if that fails
        if what != "began":
            (record / f"{key}.{'taken' if what == 'taken' else 'tar'}").write_bytes(b"" if what == "taken" else data)
    for path, content in (files or dict.fromkeys(paths(name), data)).items() if what != "began" else ():
        file = rattle / it.place(path)
        if receipts.PROOF.fullmatch(name):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content)
        else:
            file.mkdir(parents=True, exist_ok=True)
    if what == "made":
        write(rattle, it, "began")
    write(rattle, it)
    return it


def forget(rattle):
    """As if no step had left a receipt."""
    for file in (rattle / receipts.BEGUN).iterdir():
        file.unlink()


def say(file, name, *steps, **other):
    """A job's report. `other` has fields that differ from a whole one's, or None for one that it lacks."""
    data = {"part": name, "whole": True, "steps": steps, "offered": [], "shared": True, "errors": []} | other
    Path(file).write_text(json.dumps({name: its for name, its in data.items() if its is not None}), encoding="utf-8")
