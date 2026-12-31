#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""tools.py name ORDINARY MADE RESULT | compilers WORK OUT

name: an image with the build ID of the ordinary one, so that the files of both can be compared. Only for this job.
compilers: the hash, the build ID and the version of each of the trial's compilers. All have to be of one build and one version.
"""

import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

ARMS = ("base", "typeck", "pool")


def need(ok, why):
    if not ok:
        raise SystemExit(f"error: {why}")


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def build_id(data):
    """Where the 20 bytes of the build ID are in a little-endian ELF file of 64 bits."""
    need(data[:6] == b"\x7fELF\x02\x01", "not such an ELF file")
    (table,) = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = set()
    for i in range(count):
        kind, _, offset, _, _, length = struct.unpack_from("<IIQQQQ", data, table + i * size)
        at, end = offset, offset + length
        while kind == 4 and at + 12 <= end:
            name, desc, note = struct.unpack_from("<III", data, at)
            start = at + 12 + (name + 3) // 4 * 4
            if note == 3 and data[at + 12 : at + 12 + name] == b"GNU\0":
                need(desc == 20, "another kind of build ID")
                found.add(start)
            at = start + (desc + 3) // 4 * 4
    need(len(found) == 1, f"{len(found)} build IDs")
    return found.pop()


def rename(ordinary, made, result):
    old, new = Path(ordinary).read_bytes(), bytearray(Path(made).read_bytes())
    a, b = build_id(old), build_id(new)
    need(old[a : a + 20] != new[b : b + 20], "the image is the ordinary one")
    new[b : b + 20] = old[a : a + 20]
    Path(result).write_bytes(new)
    Path(result).chmod(0o700)


def compilers(work, out):
    work = Path(work)
    files = {"plain": Path("rattle/build/rattle"), **{arm: work / arm / "rattle/build/rattle" for arm in ARMS}}
    data = {}
    for name, path in files.items():
        content = path.read_bytes()
        at = build_id(content)
        version = subprocess.run([str(path.resolve()), "--version"], check=True, capture_output=True, text=True).stdout
        data[name] = {
            "sha256": digest(path),
            "bytes": len(content),
            "build_id": content[at : at + 20].hex(),
            "version": version.strip(),
        }
    Path(out).write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data, indent=1))
    need(len({it["sha256"] for it in data.values()}) == len(files), "two of the compilers are the same")
    need(len({it["build_id"] for it in data.values()}) == 1, "a build ID is another one")
    # On Linux the version doesn't name the prover. Each step does, and audit.py wants one name for all.
    need(len({it["version"] for it in data.values()}) == 1, "the versions differ")


if __name__ == "__main__":
    {"name": rename, "compilers": compilers}[sys.argv[1]](*sys.argv[2:])
