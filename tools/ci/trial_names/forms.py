# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Runs the proving steps of a build again, each from nothing, and lists every file that they leave."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FORMS = ("old", "buffers", "names")
# In this order, since each takes what the ones before it have made.
OUTPUTS = {
    "logic": "checked_logic.logic",
    "contracts": "core.contracts",
    "small": "local_items.theorem",
    "large": "core.theorem",
    "linux": "checked_linux_logic.logic",
    "verdict": "local_items.baseline.verdict",
}
STEPS = tuple(OUTPUTS)
# Files beside the modules that a later step reads. A list without them has looked in the wrong place.
READ_LATER = ("link-records", "filed-modules", "carried/sum")


def digest(path):
    with open(path, "rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def listing(root):
    """Everything below `root`, at any depth and of any kind: its kind, its permissions, and its size and hash or what it leads to."""
    found, files = {}, []
    for folder, folders, names in os.walk(root):
        for name in folders + names:
            path = Path(folder, name)
            key, mode = str(path.relative_to(root)), path.lstat().st_mode
            if stat.S_ISREG(mode):
                files.append((key, path, mode))
            elif stat.S_ISLNK(mode):
                found[key] = ["link", os.readlink(path)]
            elif stat.S_ISDIR(mode):
                found[key] = ["folder", stat.S_IMODE(mode)]
            else:
                found[key] = ["other", mode]
    with ThreadPoolExecutor(8) as pool:
        for (key, path, mode), known in zip(files, pool.map(lambda it: digest(it[1]), files)):
            found[key] = ["file", stat.S_IMODE(mode), path.stat().st_size, known]
    return found


def differences(one, other):
    return sorted(key for key in one.keys() | other.keys() if one.get(key) != other.get(key))


def kinds(found):
    """How many files there are of each kind, by their names."""
    counts = {}
    for key, it in found.items():
        name = Path(key).name
        if it[0] != "file":
            name = f"({it[0]})"
        elif "carried/" in key:
            name = "carried/" + (name if name == "sum" else "*" + Path(name).suffix)
        elif Path(name).suffix:
            name = "*" + Path(name).suffix
        counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items()))


def words_of(folder, label, words):
    """The step's words, where it writes into `folder` and reads from there what an earlier step has made."""
    words = list(words)
    for i, word in enumerate(words):
        if word in ("--output", "--checked-logic", "--contracts", "--baseline"):
            at = i + 1
        elif word.endswith(".theorem") and label == "verdict":
            at = i
        else:
            continue
        words[at] = str(folder / Path(words[at]).name)
        if word != "--output":
            assert Path(words[at]).exists(), words[at]
    assert words.count("--output") == 1
    return words


def prepared(folder, label):
    """A logic step begins in its folder, and the one for Linux with what the other has checked."""
    target = folder / OUTPUTS[label]
    assert not target.exists() and not Path(f"{target}.cache").exists(), target
    if label == "logic":
        target.mkdir()
    if label == "linux":
        shutil.copytree(folder / OUTPUTS["logic"], target)
    return target


def left_by(folder, label, before):
    """What the step has left, all of it: new names beside its output count too."""
    new = sorted({it.name for it in folder.iterdir()} - before)
    assert any(name == OUTPUTS[label] for name in new), new
    found = {}
    for name in new:
        path = folder / name
        if path.is_dir() and not path.is_symlink():
            found[name] = ["folder", stat.S_IMODE(path.stat().st_mode)]
            found.update((f"{name}/{key}", it) for key, it in listing(path).items())
        else:
            assert path.is_file() and not path.is_symlink(), path
            found[name] = ["file", stat.S_IMODE(path.stat().st_mode), path.stat().st_size, digest(path)]
    assert any(key.endswith(".oantt") for key in found), label
    return found


def run(command, cwd, env, log):
    with open(log, "wb") as stream:
        return subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode


def form_said(log, form):
    """Which form a process of the one image says that it is."""
    lines = Path(log).read_text(errors="replace").splitlines()
    said = [line for line in lines if line.startswith("names-form ")]
    assert said == ["names-form " + form], (log, said)


def write(path, value):
    Path(path).write_text(json.dumps(value, sort_keys=True, indent=0) + "\n")
