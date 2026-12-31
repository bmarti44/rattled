#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""audit.py rename ORDINARY MADE RESULT: gives an image the build ID of the ordinary one. AnTT writes it into its files, and only
with one ID for all can their bytes be compared."""

import struct
import sys
from pathlib import Path


def need(ok, why):
    if not ok:
        raise ValueError(why)


def one(items, why):
    items = list(items)
    need(len(items) == 1, (why, len(items)))
    return items[0]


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
    return one(found, "build ID")


def rename(ordinary, made, result):
    """Gives an image the build ID of the ordinary one, so that AnTT takes the same inputs and can write the same bytes."""
    old, new = ordinary.read_bytes(), bytearray(made.read_bytes())
    a, b = build_id(old), build_id(new)
    need(old != new and old[a : a + 20] != new[b : b + 20], "the flags changed nothing")
    new[b : b + 20] = old[a : a + 20]
    result.write_bytes(new)
    result.chmod(0o755)


if __name__ == "__main__":
    need(sys.argv[1] == "rename", "another command")
    rename(*map(Path, sys.argv[2:]))
