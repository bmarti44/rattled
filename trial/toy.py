#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""toy.py: a record of three small tasks, by hand, to try the replay before anything long runs.

The first declares `U : Type 1` as an axiom of the universe `Type 0`, the second checks a definition of that type, the third
gives a definition the wrong type. The answers are those that the kernel gave on a Mac.
"""
import struct
import sys


def exchange(frame, answer):
    return b"X" + struct.pack("<IQQI", 0, 1 << 20, 0, len(frame)) + frame + b"\1" + struct.pack("<I", len(answer)) + answer


def number(n):
    out = b""
    while n > 127:
        out, n = out + bytes([n & 127 | 128]), n >> 7
    return out + bytes([n])


LIMITS = number(1 << 30) * 2
# A definition: tag 1, id, nodes, level names, rank, kind, then its roots. A universe: tag 4 and its level, which is new to the door.
LEVELS = [b"\0\0\0", b"\1\1\0"]  # level 0 is 0 and level 1 is 1: number, constant, no parameter
AXIOM = b"\1" + number(9000) + number(1) + b"\4" + LEVELS[0] + b"\0" + b"\0" + b"\1" + b"\0"
GOOD = b"\1" + number(9001) + number(2) + b"\4" + b"\0" + b"\4" + LEVELS[1] + b"\0" + b"\0" + b"\0" + b"\1" + b"\0"
WRONG = b"\1" + number(9002) + number(2) + b"\4" + b"\0" + b"\4" + b"\1" + b"\0" + b"\0" + b"\0" + b"\0" + b"\1"
ANSWERS = [bytes.fromhex(text) for text in open(__file__.replace("toy.py", "toy.answers")).read().split()]
sys.stdout.buffer.write(b"K" + bytes(4) + b"D" + bytes(8)
                        + b"".join(exchange(LIMITS + part, answer) for part, answer in zip((AXIOM, GOOD, WRONG), ANSWERS, strict=True)))
