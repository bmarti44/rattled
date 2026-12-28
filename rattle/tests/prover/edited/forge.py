#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""forge.py OLD NEW TO: writes files that say what antt found in OLD, for the sources of NEW, as whoever can write to a store
of kept files could. Each has the right sums. OLD, NEW and TO are folders that hold antt's folders of the same steps."""

import hashlib
import struct
import sys
from pathlib import Path

ONE, TWO, THREE, FOUR, FIVE = (
    0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5,
)  # fmt: skip
ALL = 2**64 - 1


def turned(x, n):
    return (x << n | x >> (64 - n)) & ALL


def mixed(lane, word):
    return turned((lane + word * TWO) & ALL, 31) * ONE & ALL


def xxh64(data):
    at, size = 0, len(data)
    if size >= 32:
        a, b, c, d = (ONE + TWO) & ALL, TWO, 0, -ONE & ALL
        for w, x, y, z in struct.iter_unpack("<4Q", data[: size - size % 32]):
            a, b, c, d = mixed(a, w), mixed(b, x), mixed(c, y), mixed(d, z)
        at = size - size % 32
        found = (turned(a, 1) + turned(b, 7) + turned(c, 12) + turned(d, 18)) & ALL
        for lane in (a, b, c, d):
            found = ((found ^ mixed(0, lane)) * ONE + FOUR) & ALL
    else:
        found = FIVE
    found = (found + size) & ALL
    while at + 8 <= size:
        found = (turned(found ^ mixed(0, int.from_bytes(data[at : at + 8], "little")), 27) * ONE + FOUR) & ALL
        at += 8
    if at + 4 <= size:
        found = (turned(found ^ int.from_bytes(data[at : at + 4], "little") * ONE & ALL, 23) * TWO + THREE) & ALL
        at += 4
    for byte in data[at:]:
        found = turned(found ^ byte * FIVE & ALL, 11) * ONE & ALL
    for shift, by in ((33, TWO), (29, THREE)):
        found = (found ^ found >> shift) * by & ALL
    return f"xxh64:{found ^ found >> 32:016x}".encode()


def divided(file):
    """The lines at the top of a checked file, and the rest."""
    lines, at = [], 0
    while file.startswith(b"--@ ", at):
        end = file.index(b"\n", at) + 1
        lines.append(file[at:end])
        at = end
        if lines[-1].startswith(b"--@ body "):
            break
    return lines, file[at:]


def line(lines, key):
    return next((it for it in lines if it.startswith(b"--@ " + key + b" ")), b"")


def sealed(lines, body):
    """What antt's own `sealed` in antt-formats/src/envelope.rs makes of these."""
    made = (b"--@ seal ", b"--@ head ", b"--@ digest ", b"--@ body ")
    lines = [it for it in lines if not it.startswith(made)]
    interface = line(lines, b"interface")
    head = [it for it in lines if it != interface]
    parts = [*head, *([interface] if interface else []), body]
    seal = hashlib.sha256(b"".join(struct.pack("<Q", len(it)) + it for it in parts)).hexdigest()
    head.insert(1, b"--@ seal %s\n" % seal.encode())
    top = b"".join(head)
    top += b"--@ head %s\n" % xxh64(top) + interface
    last = b"--@ body %d\n" % len(body)
    shows, reads = (line(head, key).split() for key in (b"shows", b"reads"))
    end = len(body) - (int(reads[4]) if reads[2:3] == [b"complete"] else 0)
    begin = end - (int(shows[2]) if shows else 0)
    return top + b"--@ digest %s\n" % xxh64(top + last + body[:begin] + body[end:]) + last + body


def main():
    old, new, to = map(Path, sys.argv[1:])
    forged = 0
    for file in sorted(old.glob("*.cache/*.oantt")):
        name = file.relative_to(old)
        if not (new / name).exists():
            continue
        lines, body = divided(file.read_bytes())
        if sealed(lines, body) != file.read_bytes():
            sys.exit(f"{name} isn't what this makes of its own lines, so forge.py doesn't know the format")
        others, _ = divided((new / name).read_bytes())
        source = line(others, b"source")
        if source == line(lines, b"source"):
            continue
        (to / name).write_bytes(sealed([source if it.startswith(b"--@ source ") else it for it in lines], body))
        forged += 1
        print("forged", name)
    if not forged:
        sys.exit("nothing was forged")


if __name__ == "__main__":
    main()
