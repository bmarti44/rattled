#!/usr/bin/env python3
"""differ.py FOLDER COPIES: names each file that isn't the same in the AnTT that another machine handed on, in FOLDER, and in the one
that Bazel has built here, with its size in both. It puts both copies into COPIES, and fails if there is one."""

import hashlib
import os
import sys
import tarfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "tools/ci"))
import kept_antt

folder, copies = map(Path, sys.argv[1:])
text = (folder / kept_antt.LIST).read_text(encoding="utf-8")
if kept_antt.hashed(text) != os.environ["FILES"]:
    sys.exit("error: this isn't the list that the other machine handed on")
theirs, ours = kept_antt.read(text), kept_antt.read(kept_antt.written())
other = sorted(path for path in theirs.keys() | ours.keys() if theirs.get(path) != ours.get(path))
mine, us = os.environ["NAME"], kept_antt.name()
print(f"The other machine's name for it is {mine}, and this one's is {us}: {'the same' if mine == us else 'ANOTHER'} sources and tools")
print(f"The other machine has {len(theirs)} files and folders, this one {len(ours)}. {len(other)} differ")

wanted = {f"{kept_antt.OUTPUTS}/{path}": path for path in other}
size = {}
with tarfile.open(folder / kept_antt.ARCHIVE) as archive:
    for member in archive:
        if (path := wanted.get(member.name)) and member.isreg():
            content = archive.extractfile(member).read()
            if hashlib.sha256(content).hexdigest() != theirs[path]:
                sys.exit(f"error: {path!r} was changed on the way")
            size[path] = len(content)
            (copies / "first" / path).parent.mkdir(parents=True, exist_ok=True)
            (copies / "first" / path).write_bytes(content)
for path in other:
    file, here = kept_antt.RATTLE / "bazel-out" / path, "missing"
    if ours.get(path) == kept_antt.FOLDER:
        here = "a folder"
    elif path in ours:
        content = file.read_bytes()
        here = f"{len(content)} bytes"
        (copies / "second" / path).parent.mkdir(parents=True, exist_ok=True)
        (copies / "second" / path).write_bytes(content)
    there = f"{size[path]} bytes" if path in size else "a folder" if path in theirs else "missing"
    print(f"DIFFERS {path}: {there} on the other machine, {here} on this one")
sys.exit(bool(other))
