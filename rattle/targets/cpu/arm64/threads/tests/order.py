#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compares the rules of src/Order.antt with Arm's own model of its memory, `aarch64.cat`, which `herd7` runs.

  order.py run DIR          writes small programs with threads as litmus tests, runs `herd7` on each, and does what `compare` does
  order.py compare DIR      each result in DIR/log, which has what `herd7` said, must be one that the rules allow
  order.py copied RATTLE    whether the rules in this folder are still those that were copied

The workflow Thread order does the first, and each check of the repository the last. `SLOW` names the programs that take `herd7`
too long, so `run` leaves them out. All others have to finish.

**The rules are copied into `Machine` below, by hand.** Each step there names the constructor that it stands for. No test shows
that the copy is right, so read the two side by side. `COPIED` has hashes of the files that `Machine` was last compared with, so
that nobody can change a rule and forget the copy.

A rule that allows too little would make a false theorem. So for each way to be too strict that we thought of, `STRICTER` has a
program in `named` whose result Arm's model shows, and which the stricter rule doesn't allow. `compare` checks that too: it runs
each stricter machine on the same log, and its program has to be refused.

**One thing it can't show: that a store which isn't whole may write a byte several times** (`AreItsBytes`). Arm's manual says so of
an instruction that an exception interrupts and that then runs again (DDI 0487, B2.2.1), but `aarch64.cat` has no such
exception. So "none refused" says nothing about it, and `Machine` writes each byte once.
"""

import argparse
import hashlib
import json
import multiprocessing
import os
import random
import re
import subprocess
import sys
from multiprocessing.pool import ThreadPool

# The files that have the rules, and where a process uses them, each with a hash of its text without comments.
COPIED = {
    "targets/cpu/arm64/threads/src/Order.antt": "f7c39d462f6bea5d",
    "compiler/backend/refinement/threads/src/Buffers.antt": "82c19d053f7283c9",
    "targets/os/linux/threads/src/Process.antt": "ff993f390eb62984",
    "targets/os/macos/threads/src/Process.antt": "73fdef9fe321cf52",
}
SLOW = {"T00759", "T02323", "T02676", "T02753", "T03310", "T03463", "T03754"}  # more than ten minutes each

MEMORY = 24  # bytes: x has 16 and y has 8
# An instruction is (name, size, register, address, value). Of an exchange, `value` is what it stores or adds, and of `CASAL` a
# pair: what it expects and what it stores.
LOADS = {"LDAPR", "LDAR", "LDR"}
STORES = {"STR", "STLR"}
UPDATES = {"SWPAL", "LDADDAL", "CASAL"}
WEAKER = {"SWPL", "SWPA"}  # `herd7` alone gets these
WAITS_FOR_STORES = UPDATES | {"DMB ISH"}  # `waits_for_stores`

STRICTER = {  # a stricter rule: the named program that has to notice
    "a load waits for its thread's own stores to the same bytes": "own-store",
    "a load waits for its thread's own stores to a part of its bytes": "own-part",
    "a load waits for all of its thread's stores": "late-store",
    "a load waits for an older STLR": "late-stlr",
    "an STLR runs only once older stores have landed": "late-store-stlr",
    "an STLR runs only once older STLRs have landed": "late-stlr-stlr",
    "an STLR runs only once the parts of an older store have landed": "late-part-stlr",
    "a plain store passes older ones only while no newer STLR waits": "passes-before-stlr",
    "a plain store waits for older plain ones": "store-passes-store",
    "a plain store waits for an older STLR": "store-passes-stlr",
    "DMB ISHLD waits for stores": "ishld",
    "a store of 16 bytes is whole": "wide-store",
    "a store across an 8-byte line is whole": "unaligned-store",
    "a store at an odd address is whole": "odd-store",
    "the bytes of a store land in order": "wide-store",
    "a load of 16 bytes is whole": "wide-load",
    "a load across an 8-byte line is whole": "unaligned-load",
    "a load at an odd address is whole": "odd-load",
    "the bytes of a load are read in order": "wide-load-backwards",
}


def hash_of(path):
    with open(path, encoding="utf-8") as file:
        lines = [line.partition("  -- ")[0].rstrip() for line in file if not line.lstrip().startswith("--")]
    return hashlib.sha256("\n".join(filter(None, lines)).encode()).hexdigest()[:16]


def copied(rattle):
    """Whether the rules are still those that `Machine` was compared with."""
    good = True
    for path, known in COPIED.items():
        try:
            has = hash_of(os.path.join(rattle, path))
        except FileNotFoundError:
            good = False
            print(f"rattle/{path} isn't there, and `Machine` in cpu/arm64/threads/tests/order.py has a copy of its rules")
            print("  Find where they are now, and name that file in COPIED there")
            continue
        if has != known:
            good = False
            print(f"rattle/{path} changed, and `Machine` in cpu/arm64/threads/tests/order.py has a copy of its rules")
            print("  First compare the changed lines with `Machine`, which must never allow what the rules don't, and mend it.")
            print(f"  Then write {has} into COPIED there, and run the workflow Thread order. If the change has nothing")
            print("  to do with the order of accesses, say so in the commit")
    return good


class TooMany(Exception):
    pass


def is_whole(address, size):
    return size <= 8 and address % size == 0


class Machine:
    """**This may allow less than the rules, and never more.** Then, if it allows all that Arm's model shows, so do they. Check just
    that before you renew a hash in `COPIED`.

    It is `Buffered`, with registers and a place in the code for each thread. A store is ((address, byte), ...), whether it's
    unordered, and whether it's a part of one. `got` is what `with_byte` has collected, or None.

    It leaves out two things, since they could only hide a mistake here:
    - Where they go byte by byte, this goes by `parts`: neighbours that each access of the program has both or neither of, up to
      an 8-byte line.
    - `AreItsBytes` lets a store write a byte several times, and here it writes each once."""

    def __init__(self, program, stricter=None, cap=300000):
        self.program, self.stricter, self.cap = program, stricter, cap
        users = [
            [(at, size) for code in program for _, size, _, at, _ in code if size and at <= b < at + size] for b in range(MEMORY)
        ]
        self.part = [0] * MEMORY  # the first byte of each one's part
        for b in range(1, MEMORY):
            self.part[b] = self.part[b - 1] if b % 8 and users[b] == users[b - 1] else b

    def parts(self, address, size):
        """As offsets from the address: where each part begins and ends."""
        begins = [i for i in range(size) if i == 0 or self.part[address + i] != self.part[address + i - 1]]
        return list(zip(begins, [*begins[1:], size], strict=True))

    def seen(self, ram, buffer, address):  # `seen_by`
        for patch, _, _ in reversed(buffer):
            for at, byte in patch:
                if at == address:
                    return byte
        return ram[address]

    def word(self, ram, buffer, address, size):
        return sum(self.seen(ram, buffer, address + i) << 8 * i for i in range(size))

    def is_whole(self, name, address, size):
        kind = "store" if name in STORES else "load"
        if size == 16 and self.stricter == f"a {kind} of 16 bytes is whole":
            return True
        if size == 8 and address % 8 and self.stricter == f"a {kind} across an 8-byte line is whole":
            return True
        if address % 2 and size == 2 and self.stricter == f"a {kind} at an odd address is whole":
            return True
        return is_whole(address, size)

    def stores_of(self, name, address, size, word):  # `Acts.stores` and `Acts.stores_bytes`
        patch = tuple((address + i, word >> 8 * i & 255) for i in range(size))
        if self.is_whole(name, address, size):
            return ((patch, name != "STLR", False),)
        return tuple((patch[a:b], True, True) for a, b in self.parts(address, size))  # `each_byte`

    def may_load(self, name, buffer, address, size):
        """Always, but for a stricter rule."""
        mine = {address + i for i in range(size)}
        both = [mine & {at for at, _ in patch} for patch, _, _ in buffer]
        return not {
            "a load waits for its thread's own stores to the same bytes": any(it == mine for it in both),
            "a load waits for its thread's own stores to a part of its bytes": any(it and it != mine for it in both),
            "a load waits for all of its thread's stores": bool(buffer),
            "a load waits for an older STLR": any(not is_unordered for _, is_unordered, _ in buffer),
        }.get(self.stricter, False)

    def may_pass(self, buffer, i):  # the last premise of `passes`
        older, (patch, _, is_part), newer = buffer[:i], buffer[i], buffer[i + 1 :]
        if any(at == place for old, _, _ in older for place, _ in old for at, _ in patch):
            return False
        return not {
            "a plain store waits for older plain ones": any(is_unordered and not of_it for _, is_unordered, of_it in older),
            "a plain store waits for an older STLR": any(not is_unordered for _, is_unordered, _ in older),
            "a plain store passes older ones only while no newer STLR waits": any(not is_unordered for _, is_unordered, _ in newer),
            "the bytes of a store land in order": is_part and any(of_it for _, _, of_it in older),
        }.get(self.stricter, False)

    def nexts(self, state):
        places, registers, gots, ram, buffers = state

        def put(table, at, it):
            return (*table[:at], it, *table[at + 1 :])

        def store(ram, patch):  # `patched`
            ram = bytearray(ram)
            for at, byte in patch:
                ram[at] = byte
            return bytes(ram)

        for t, code in enumerate(self.program):
            buffer = buffers[t]
            for i, (patch, is_unordered, _) in enumerate(buffer):
                if i == 0:  # `Lands.lands`
                    yield places, registers, gots, store(ram, patch), put(buffers, t, buffer[1:])
                elif is_unordered and self.may_pass(buffer, i):  # `Passes.passes`, without the empty store
                    yield places, registers, gots, store(ram, patch), put(buffers, t, buffer[:i] + buffer[i + 1 :])
            if places[t] == len(code):
                continue
            name, size, into, address, value = code[places[t]]
            on = put(places, t, places[t] + 1)
            mine = registers[t]
            if name in WAITS_FOR_STORES and buffer:
                continue  # `IsHeld`
            if name == "DMB ISHLD" and buffer and self.stricter == "DMB ISHLD waits for stores":
                continue
            if name == "STLR" and {
                "an STLR runs only once older stores have landed": bool(buffer),
                "an STLR runs only once older STLRs have landed": any(not is_unordered for _, is_unordered, _ in buffer),
                "an STLR runs only once the parts of an older store have landed": any(is_part for _, _, is_part in buffer),
            }.get(self.stricter, False):
                continue
            if name in ("DMB ISH", "DMB ISHLD"):  # `Acts.computes`
                yield on, registers, gots, ram, buffers
            elif name in LOADS and self.is_whole(name, address, size):  # `Acts.loads`
                if self.may_load(name, buffer, address, size):
                    yield on, put(registers, t, put(mine, into, self.word(ram, buffer, address, size))), gots, ram, buffers
            elif name in LOADS:  # `Next.loads_byte`, and `Next.has_loaded` after the last one
                got = gots[t] or (None,) * size
                for a, b in self.parts(address, size):
                    if got[a] is None and self.may_load(name, buffer, address, size):
                        more = got[:a] + tuple(self.seen(ram, buffer, address + i) for i in range(a, b)) + got[b:]
                        if None in more:
                            yield places, registers, put(gots, t, more), ram, buffers
                        else:
                            word = sum(byte << 8 * n for n, byte in enumerate(more))
                            yield on, put(registers, t, put(mine, into, word)), put(gots, t, None), ram, buffers
                        if self.stricter == "the bytes of a load are read in order":
                            break
            elif name in STORES:  # `Acts.stores`
                after = buffer + self.stores_of(name, address, size, value)
                yield on, registers, gots, ram, put(buffers, t, after)
            else:  # `Acts.updates`
                old = self.word(ram, buffer, address, size)
                new = (value[1] if old == value[0] else old) if name == "CASAL" else value if name == "SWPAL" else old + value
                patch = tuple((address + i, new >> 8 * i & 255) for i in range(size))
                yield on, put(registers, t, put(mine, into, old)), gots, store(ram, patch), buffers

    def ends(self):
        """All that the registers and memory can be once all is done and has landed."""
        n = len(self.program)
        first = ((0,) * n, tuple((0,) * registers_in(code) for code in self.program), (None,) * n, bytes(MEMORY), ((),) * n)
        known, todo, ends = {first}, [first], set()
        while todo:
            state = todo.pop()
            is_last = True
            for it in self.nexts(state):
                is_last = False
                if it not in known:
                    known.add(it)
                    todo.append(it)
            if is_last:
                assert all(at == len(code) for at, code in zip(state[0], self.program)) and not any(state[4])
                ends.add((state[1], state[3]))
            if len(known) > self.cap:
                raise TooMany
        return ends


def registers_in(code):
    return sum(it[2] is not None for it in code)


# ## Programs


def thread(*code):
    """Numbers the registers. Each `LDR` gets the barrier that `HasBarrierNext` asks for."""
    out = []
    for it in code:
        name, size, address, value = ((*it, None, None, None))[:4]
        reads = name in LOADS | UPDATES | WEAKER
        out.append((name, size, registers_in(out) if reads else None, address, value))
        if name == "LDR":
            out.append(("DMB ISHLD", None, None, None, None))
    return tuple(out)


def times(byte, size):
    return int.from_bytes(bytes([byte] * size), "little")


X, Y = 0, 16
ISH, ISHLD = ("DMB ISH",), ("DMB ISHLD",)


def named():
    """Name: the program, a test of its registers, and whether Arm's model shows a result that passes it."""

    def ld(at, size=8, name="LDAPR"):
        return (name, size, at)

    def st(at, size=8, byte=1, name="STR"):
        return (name, size, at, times(byte, size))

    one = times(1, 8)

    def both_old(r):
        return r[0][-1] == 0 and r[1][-1] == 0

    def new_then_old(r):
        return r[1][0] != 0 and r[1][1] == 0

    out = {
        "own-store": (
            (thread(st(X), ld(X), ld(Y)), thread(st(Y), ld(Y), ld(X))),
            lambda r: both_old(r) and r[0][0] == r[1][0] == one,
            True,
        ),
        # Its own four bytes are there, and the other thread's aren't, although both threads then miss each other's stores.
        "own-part": (
            (thread(st(X, 4), ld(X), ld(Y)), thread(st(Y, 4), ld(Y), ld(X))),
            lambda r: both_old(r) and r[0][0] == r[1][0] == times(1, 4),
            True,
        ),
        "late-store": ((thread(st(X), ld(Y)), thread(st(Y), ld(X))), both_old, True),
        "late-stlr": ((thread(st(X, name="STLR"), ld(Y)), thread(st(Y, name="STLR"), ld(X))), both_old, True),
        # The older store waits with the STLR, and both land after the load.
        "late-store-stlr": ((thread(st(X), st(X + 8, name="STLR"), ld(Y)), thread(st(Y), ISH, ld(X))), both_old, True),
        "late-stlr-stlr": (
            (thread(st(X, name="STLR"), st(X + 8, name="STLR"), ld(Y)), thread(st(Y), ISH, ld(X))),
            both_old,
            True,
        ),
        "late-part-stlr": (
            (thread(st(X, 16), st(Y, 4, name="STLR"), ld(Y + 4, 4)), thread(st(Y + 4, 4), ISH, ld(X))),
            both_old,
            True,
        ),
        # The second store lands before the first, while the STLR waits.
        "passes-before-stlr": (
            (
                thread(st(X, 4), st(X + 4, 4), st(X + 8, 4, name="STLR"), ld(Y)),
                thread(st(Y), ISH, ld(X + 4, 4), ld(X + 4, 4), ld(X, 4)),
            ),
            lambda r: r[0][0] == 0 and r[1][0] == 0 and r[1][1] != 0 and r[1][2] == 0,
            True,
        ),
        "store-passes-store": ((thread(st(X), st(Y)), thread(ld(Y), ld(X))), new_then_old, True),
        "store-passes-stlr": ((thread(st(X, name="STLR"), st(Y)), thread(ld(Y), ld(X))), new_then_old, True),
        "ishld": ((thread(st(X), ISHLD, ld(Y)), thread(st(Y), ISHLD, ld(X))), both_old, True),
        "wide-store": ((thread(st(X, 16)), thread(ld(X + 8), ld(X))), new_then_old, True),
        "unaligned-store": ((thread(st(X + 4)), thread(ld(X + 8, 4), ld(X + 4, 4))), new_then_old, True),
        "odd-store": ((thread(st(X + 1, 2)), thread(ld(X + 2, 1), ld(X + 1, 1))), new_then_old, True),
        "wide-load": ((thread(st(X), ISH, st(X + 8)), thread(ld(X, 16, "LDR"))), lambda r: r[1][0] == one << 64, True),
        "wide-load-backwards": ((thread(st(X + 8), ISH, st(X)), thread(ld(X, 16, "LDR"))), lambda r: r[1][0] == one, True),
        "unaligned-load": (
            (thread(st(X + 4, 4), ISH, st(X + 8, 4)), thread(ld(X + 4, 8, "LDR"))),
            lambda r: r[1][0] == times(1, 4) << 32,
            True,
        ),
        "odd-load": ((thread(st(X + 1, 1), ISH, st(X + 2, 1)), thread(ld(X + 1, 2, "LDR"))), lambda r: r[1][0] == 256, True),
        # What the rules forbid, Arm's model has to forbid too.
        "stlr-waits": ((thread(st(X), st(Y, name="STLR")), thread(ld(Y), ld(X))), new_then_old, False),
        "loads-in-order": ((thread(st(X), ISH, st(Y)), thread(ld(Y), ld(X))), new_then_old, False),
        "ldr-in-order": ((thread(st(X), ISH, st(Y)), thread(ld(Y, 8, "LDR"), ld(X, 8, "LDR"))), new_then_old, False),
        "store-after-load": ((thread(ld(X), st(Y)), thread(ld(Y), st(X))), lambda r: r[0][0] and r[1][0], False),
        "whole-store": ((thread(st(X)), thread(ld(X + 4, 4), ld(X, 4))), new_then_old, False),
        "whole-load": ((thread(st(X, 4), ISH, st(X + 4, 4)), thread(ld(X))), lambda r: r[1][0] == times(1, 4) << 32, False),
        "one-memory": (
            (thread(st(X)), thread(ld(X), ld(Y)), thread(st(Y)), thread(ld(Y), ld(X))),
            lambda r: r[1][0] and not r[1][1] and r[3][0] and not r[3][1],
            False,
        ),
        "ish": ((thread(st(X), ISH, ld(Y)), thread(st(Y), ISH, ld(X))), both_old, False),
        # An older store lands before the exchange does, and before what follows it.
        "swpal": ((thread(("SWPAL", 8, X, one), ld(Y)), thread(("SWPAL", 8, Y, one), ld(X))), both_old, False),
        "ldaddal": ((thread(("LDADDAL", 8, X, one), ld(Y)), thread(("LDADDAL", 8, Y, one), ld(X))), both_old, False),
        "casal": ((thread(("CASAL", 8, X, (0, one)), ld(Y)), thread(("CASAL", 8, Y, (0, one)), ld(X))), both_old, False),
        "store-swpal-load": (
            (thread(st(X), ("SWPAL", 4, X + 8, 1), ld(Y)), thread(st(Y), ("SWPAL", 4, X + 12, 1), ld(X))),
            both_old,
            False,
        ),
        "store-swpal": ((thread(st(X), ("SWPAL", 8, Y, one)), thread(ld(Y), ld(X))), new_then_old, False),
        # Either half of `SWPAL`'s promise alone isn't enough for that.
        "store-swpl-load": (
            (thread(st(X), ("SWPL", 4, X + 8, 1), ld(Y)), thread(st(Y), ("SWPL", 4, X + 12, 1), ld(X))),
            both_old,
            True,
        ),
        "store-swpa-load": (
            (thread(st(X), ("SWPA", 4, X + 8, 1), ld(Y)), thread(st(Y), ("SWPA", 4, X + 12, 1), ld(X))),
            both_old,
            True,
        ),
        # A `CASAL` that fails orders nothing before it. This is why `IsInOrder` asks for an empty queue there.
        "store-casal-fails": (
            (thread(st(X), ("CASAL", 4, X + 8, (3, 1)), ld(Y)), thread(st(Y), ("CASAL", 4, X + 12, (3, 1)), ld(X))),
            both_old,
            True,
        ),
        "store-ish-casal-fails": (
            (thread(st(X), ISH, ("CASAL", 4, X + 8, (3, 1)), ld(Y)), thread(st(Y), ISH, ("CASAL", 4, X + 12, (3, 1)), ld(X))),
            both_old,
            False,
        ),
    }
    return out


# The rules don't describe these, so their results aren't compared.
NOT_DESCRIBED = {"store-casal-fails", "store-swpl-load", "store-swpa-load"}


def draw(rng):
    """Accesses of 4, 8 and 16 bytes at multiples of 4. Smaller ones take `herd7` too long, and have named programs."""
    threads = rng.choice([2, 2, 2, 3])
    lines = rng.choice([[X, X + 4, X + 8], [X, X + 8, Y], [X, X + 4, Y], [X + 4, X + 8, Y]])

    def one(byte):
        name = rng.choice(
            ["LDAPR"] * 5 + ["LDAR", "LDR", "LDR", "LDR"] + ["STR"] * 6 + ["STLR"] * 2 + ["SWPAL", "LDADDAL", "CASAL"]
        )
        size = rng.choice([4, 4, 8, 8, 8, 16] if name in ("LDR", "STR") else [4, 8, 8])
        at = rng.choice(lines)
        if size == 16:
            at = X
        elif name not in ("LDR", "STR"):
            at -= at % size
        elif at + size > MEMORY or at < Y < at + size:
            at -= at % 8
        if name in LOADS:
            return [(name, size, at)]
        if name == "CASAL":
            return [ISH, (name, size, at, (rng.choice([0, 0, times(1, size)]), times(byte, size)))]
        return [(name, size, at, times(byte, size))]

    def code(t):
        out = []
        for i in range(rng.choice([1, 2, 2, 3] if threads == 2 else [1, 2, 2])):
            if out and rng.random() < 0.12:
                out.append(rng.choice([ISH, ISHLD]))
            out += one(1 + 4 * t + i)
        return thread(*out)

    return tuple(code(t) for t in range(threads))


# ## The same programs for `herd7`

FREE = [n for n in range(29) if n not in (9, 10, 18, 20)]  # X9 and X10 have the places, and X20 takes constants


def pieces(program, address, size):
    """What stands for one access: (offset, size) of each. `herd7` takes any access as whole. Arm's manual doesn't promise that of
    one that isn't aligned or has 16 bytes, so its parts are accesses of their own here, with nothing that orders them."""
    if is_whole(address, size):
        return [(0, size)]
    out = []
    for a, b in Machine(program).parts(address, size):
        while a < b:
            step = max(n for n in (1, 2, 4, 8) if a + n <= b and (address + a) % n == 0)
            out.append((a, step))
            a += step
    return out


def places_of(program):
    """For each thread, the register that has each address, and for each load its pieces with their registers."""
    out = []
    for code in program:
        free, bases, loaded = iter(FREE), {X: 9, Y: 10}, {}
        for _name, size, into, at, _ in code:
            if size:
                for offset, _ in pieces(program, at, size):
                    if at + offset not in bases:
                        bases[at + offset] = next(free)
            if into is not None:
                loaded[into] = [(offset, step, next(free)) for offset, step in pieces(program, at, size)]
        out.append((bases, loaded))
    return out


def litmus(program, name):
    columns = []
    places = places_of(program)
    tails = {1: "B", 2: "H", 4: "", 8: ""}
    for code, (bases, loaded) in zip(program, places, strict=True):
        lines = []
        for at, base in bases.items():
            if at not in (X, Y):
                lines.append(f"ADD X{base},X{9 if at < Y else 10},#{at if at < Y else at - Y}")

        def constant(into, word, size, lines=lines):
            letter = "X" if size == 8 else "W"
            lines.append(f"MOV {letter}{into},#{word & 0xFFFF}")
            for part in range(1, max(size, 2) // 2):
                if word >> 16 * part & 0xFFFF:
                    lines.append(f"MOVK {letter}{into},#{word >> 16 * part & 0xFFFF},LSL #{16 * part}")
            return f"{letter}{into}"

        for op, size, into, at, value in code:
            if op.startswith("DMB"):
                lines.append(op)
            elif op == "CASAL":
                register = constant(loaded[into][0][2], value[0], size)
                lines.append(f"CASAL {register},{constant(20, value[1], size)},[X{bases[at]}]")
            elif op in UPDATES | WEAKER:
                letter = "X" if size == 8 else "W"
                lines.append(f"{op} {constant(20, value, size)},{letter}{loaded[into][0][2]},[X{bases[at]}]")
            elif op in LOADS:
                for offset, step, register in loaded[into]:
                    lines.append(f"{op}{tails[step]} {'X' if step == 8 else 'W'}{register},[X{bases[at + offset]}]")
            else:
                for offset, step in pieces(program, at, size):
                    word = constant(20, value >> 8 * offset & 256**step - 1, step)
                    lines.append(f"{op}{tails[step]} {word},[X{bases[at + offset]}]")
        columns.append(lines)
    height = max(map(len, columns))
    rows = [" | ".join(c[i] if i < len(c) else "" for c in columns) for i in range(height)]
    shown = [(t, register) for t, (_, loaded) in enumerate(places) for it in loaded.values() for _, _, register in it]
    start = [f"{t}:X9=x; {t}:X10=y;" for t in range(len(program))] + [f"uint64_t {t}:X{r}=0;" for t, r in shown]
    return "\n".join(
        [
            f"AArch64 {name}",
            "{",
            "uint64_t x[2]={0,0};",
            "uint64_t y=0;",
            *start,
            "}",
            " " + " | ".join(f"P{t}" for t in range(len(program))) + " ;",
            *(f" {row} ;" for row in rows),
            "locations [" + "".join(f"{t}:X{r}; " for t, r in shown) + "x; y;]",
            "exists (true)",
            "",
        ]
    )


def number(text):
    return int(text, 0) % 2**64


def results(lines, programs):
    """What `herd7` shows for each program, as `Machine.ends` gives it."""
    found, name = {}, None
    places = {name: places_of(program) for name, program in programs.items()}
    for line in lines:
        if line.startswith("Test "):
            name = line.split()[1]
            found[name] = set()
        elif name and "=" in line and line.rstrip().endswith(";"):
            words = {(int(t), int(r)): number(n) for t, r, n in re.findall(r"(\d):X(\d+)=(-?\w+);", line)}
            memory = re.search(r"x=\{(-?\w+),(-?\w+)\};", line).groups() + re.search(r"\[?\by\]?=(-?\w+);", line).groups()
            memory = b"".join(number(n).to_bytes(8, "little") for n in memory)
            registers = tuple(
                tuple(sum(words[t, register] << 8 * offset for offset, _, register in it) for it in loaded.values())
                for t, (_, loaded) in enumerate(places[name])
            )
            found[name].add((registers, memory))
    return found


def write(args):
    rng = random.Random(args.seed)
    programs = {name: it[0] for name, it in named().items()}
    drawn = 0
    while drawn < args.count:
        program = draw(rng)
        if any(it[0] in STORES | UPDATES for code in program for it in code):
            programs[f"T{drawn:05}"] = program
            drawn += 1
    os.makedirs(args.folder)
    for name, program in programs.items():
        with open(os.path.join(args.folder, name + ".litmus"), "w") as out:
            out.write(litmus(program, name))
    with open(os.path.join(args.folder, "programs.json"), "w") as out:
        json.dump(programs, out)
    return programs


def herd(path, seconds):
    """What `herd7` says of one program, and what went wrong."""
    command = ["herd7", "-model", "aarch64.cat", "-variant", "mixed", "-hexa", "true", path]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        return "", f"it took over {seconds} seconds"
    return (done.stdout, "") if done.returncode == 0 else ("", f"status {done.returncode}: {done.stderr[-500:]}")


def run(args):
    names = [name for name in write(args) if name not in SLOW]
    with ThreadPool(args.jobs) as pool:
        said = pool.map(lambda name: herd(os.path.join(args.folder, name + ".litmus"), args.seconds), names, 1)
    with open(os.path.join(args.folder, "log"), "w") as log:
        log.writelines(out for out, _ in said)
    for name, (_, error) in zip(names, said, strict=True):
        if error:
            print(f"{name}: {error}")
    return compare(args)


def tuples(it):
    return tuple(map(tuples, it)) if isinstance(it, list) else it


def compare_one(job):
    name, program, had = job
    try:
        allowed = Machine(program).ends()
    except TooMany:
        return name, None, 0
    return name, sorted(had - allowed), len(allowed - had)


def text_of(program):
    lines = []
    for t, code in enumerate(program):
        shown = [
            name + ("" if size is None else f" {size} bytes at {at}") + ("" if value is None else f", {value}")
            for name, size, _, at, value in code
        ]
        lines.append(f"  {t}: " + "; ".join(shown))
    return "\n".join(lines)


def compare(args):
    """Whether all is as it should be."""
    with open(os.path.join(args.folder, "programs.json")) as it:
        programs = {name: tuples(program) for name, program in json.load(it).items()}
    with open(os.path.join(args.folder, "log")) as lines:
        found = results(lines, programs)
    good = True
    for name, (program, test, due) in named().items():
        assert programs[name] == program
        had = {it for it in found.get(name, ())}
        is_shown = any(test(registers) for registers, _ in had)
        right = bool(had) and is_shown == due
        good = good and right
        says = "shows" if is_shown else "forbids" if had else "SAYS NOTHING on"
        print(f"{name:22} Arm's model {says} it, {'as it should be' if right else 'WRONG'}")
    for rule, name in STRICTER.items():
        program = programs[name]
        wrong = found.get(name, set()) - Machine(program, rule).ends()
        good = good and bool(wrong)
        print("if {}: {} {}".format(rule, name, "is refused" if wrong else "is STILL ALLOWED, so nothing would notice"))
    jobs = [(name, programs[name], had) for name, had in found.items() if had and name not in NOT_DESCRIBED]
    with multiprocessing.Pool(args.jobs) as pool:
        out = pool.map(compare_one, jobs, 4)
    wrong = [it for it in out if it[1]]
    skipped = [name for name, bad, _ in out if bad is None]
    missing = [name for name in programs if not found.get(name) and name not in SLOW]
    ends = sum(len(found[name]) for name, bad, _ in out if bad is not None)
    print(
        f"{len(jobs)} of {len(programs) - len(NOT_DESCRIBED)} programs have results from herd7, {len(skipped)} of these too "
        f"large for the rules' copy; {ends} results; {sum(it[2] for it in out)} that only the rules allow; {len(wrong)} programs "
        "with a result that the rules refuse"
    )
    compared = [it for name, bad, _ in out if bad is not None for it in [[i for code in programs[name] for i in code]]]
    for what, test in {
        "an access of 16 bytes": lambda name, size, at: size == 16,
        "one across an 8-byte line": lambda name, size, at: size == 8 and at % 8,
        "an LDR with its barrier": lambda name, size, at: name == "LDR",
        "an STLR": lambda name, size, at: name == "STLR",
        "an update": lambda name, size, at: name in UPDATES,
    }.items():
        print(f"  {sum(any(test(name, size, at) for name, size, _, at, _ in it) for it in compared):5} of the compared have {what}")
    for name, bad, _ in sorted(wrong, key=lambda it: sum(map(len, programs[it[0]])))[:3]:
        print(name + "\n" + text_of(programs[name]) + "\n  Arm's model shows " + str(bad[0]))
    if missing:
        print(f"error: herd7 gave no result for {len(missing)} programs: {' '.join(missing)}")
    return good and not wrong and not missing and not skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["run", "compare", "copied"])
    parser.add_argument("folder")
    parser.add_argument("--count", type=int, default=4000, help="how many random programs, beside the named ones")
    parser.add_argument("--seed", type=int, default=1, help="SLOW is for 1 only")
    parser.add_argument("--seconds", type=int, default=1000, help="how long herd7 may take for each")
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    args = parser.parse_args()
    if args.what == "copied":
        sys.exit(not copied(args.folder))
    is_same = copied(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../.."))
    sys.exit(not (is_same and {"run": run, "compare": compare}[args.what](args)))
