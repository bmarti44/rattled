#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Starts an executable of ours on ARM64 Linux, and compares the process at its first instruction with `Starts`.

start.py PROGRAM

It reads the file by the same rules as `executable_of` in ../src/Loading.antt, written again here, since AnTT can't evaluate
that over a file of this size. It does so for several arguments, environments and limits of the stack, for the file as it is
and for copies that ask for another alignment, each a few times, since Linux chooses the addresses at random. Once it gives
Linux as many strings as it takes, and then a byte more, which Linux has to refuse. Once it fills a small stack with
arguments: the runtime's lowest probe is above SP then, and the program has to give up.

It can't notice a change that was made only in `Starts`, since the conditions here are written by hand from it. Of a long run
of zeros it reads only both ends.
"""

import ctypes
import errno
import os
import re
import resource
import signal
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE = 4096
USER_END = 2**48
LARGEST_STACK = (2**47 - 4096) // 6
LARGEST_EXECUTABLE = 2**43
MOST_STRINGS = 6 * 2**20
LONGEST_STRING = 2**17  # with its zero
TIMES = 20

PTRACE_TRACEME, PTRACE_KILL, PTRACE_GETREGSET = 0, 8, 0x4204
NT_PRSTATUS, NT_PRFPREG = 1, 2
ALIGNMENT = 64 + 56 + 48  # the place of the first loaded segment's alignment in the file

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
failures = []


def check(ok, what):
    if not ok:
        print("FAILED:", what)
        failures.append(what)


def in_pages(size):
    return -(-size // PAGE) * PAGE


class Executable:
    """The file, as `executable_of` reads it."""

    def __init__(self, data):
        self.data = data
        header = struct.unpack_from("<QQQQQQQH", data)
        self.entry = header[3]
        assert header[:3] == (0x00010102464C457F, 0, 0x0000000100B70003), "the first 24 bytes"
        assert header[4] == 64 and header[6:] == (0x0038004000000000, 7), "the headers' places and sizes"
        for index, kind, rights in ((0, 6, 4), (4, 2, 4), (5, 0x6474E551, 6), (6, 4, 4)):
            self.segment(index, kind, rights)
        first, code, last = self.loaded = [self.segment(1, 1, 4), self.segment(2, 1, 5), self.segment(3, 1, 6)]
        assert first["address"] == 0 and code["address"] == first["size"], "they follow each other"
        assert last["address"] == code["address"] + code["size"], "they follow each other"
        assert first["size"] % PAGE == code["size"] % PAGE == last["stored"] % PAGE == 0, "whole pages"
        assert all(it["size"] > 0 for it in self.loaded), "none is empty"
        assert first["stored"] == first["size"] and code["stored"] == code["size"], "only the last one ends in zeros"
        assert last["stored"] <= last["size"] and last["address"] + last["stored"] <= len(data), "it is in the file"
        self.align, self.end = first["align"], last["address"] + in_pages(last["size"])
        assert self.align > 0 and self.align % PAGE == 0 and 2**63 % self.align == 0, "the program's alignment"
        assert code["align"] == last["align"] == PAGE, "the other alignments"
        assert self.end + self.align <= LARGEST_EXECUTABLE, "there is a place for it"
        assert self.entry % 4 == 0 and code["address"] <= self.entry < last["address"], "the entry is in the code"

    def segment(self, index, kind, rights):
        found = struct.unpack_from("<IIQQQQQQ", self.data, 64 + 56 * index)
        assert found[:2] == (kind, rights) and found[2] == found[3], f"program header {index}"
        return dict(zip(("address", "stored", "size", "align"), (found[3], *found[5:]), strict=True))


class Vector(ctypes.Structure):
    _fields_ = (("base", ctypes.c_void_p), ("length", ctypes.c_size_t))


class Started:
    """A process that stops before its first instruction."""

    def __init__(self, path, arguments, environment, limit):
        lists = [(ctypes.c_char_p * (len(it) + 1))(*it, None) for it in (arguments, environment)]
        self.id = os.fork()
        if self.id == 0:
            resource.setrlimit(resource.RLIMIT_STACK, limit)
            if libc.ptrace(PTRACE_TRACEME, 0, None, None) == 0:
                libc.execve(path, *lists)
            os._exit(ctypes.get_errno())
        _, status = os.waitpid(self.id, 0)
        if os.WIFEXITED(status):
            raise OSError(os.WEXITSTATUS(status), "Linux doesn't start it")
        # Linux stops a traced process with this signal once it has loaded the program.
        is_at_start = os.WIFSTOPPED(status) and os.WSTOPSIG(status) == signal.SIGTRAP
        assert is_at_start, f"it doesn't stop at its start: {status:#x}"
        registers = self.registers(NT_PRSTATUS, 34 * 8)
        self.sp, self.pc = struct.unpack_from("<QQ", registers, 31 * 8)
        self.control = struct.unpack_from("<I", self.registers(NT_PRFPREG, 528), 32 * 16 + 4)[0]
        self.memory = open(f"/proc/{self.id}/mem", "rb", buffering=0)  # noqa: SIM115
        self.maps = []
        for line in Path(f"/proc/{self.id}/maps").read_text().splitlines():
            found = re.fullmatch(r"(\w+)-(\w+) (\S+) \S+ \S+ \d+ *(.*)", line)
            self.maps.append((int(found[1], 16), int(found[2], 16), found[3], found[4]))

    def registers(self, kind, size):
        found = ctypes.create_string_buffer(size)
        vector = Vector(ctypes.addressof(found), size)
        if libc.ptrace(PTRACE_GETREGSET, self.id, kind, ctypes.addressof(vector)) == -1:
            raise OSError(ctypes.get_errno(), "ptrace")
        return found.raw

    def read(self, address, size):
        self.memory.seek(address)
        found = b""
        while len(found) < size:
            more = self.memory.read(size - len(found))
            assert more, f"{address + len(found):#x} can't be read"
            found += more
        return found

    def word(self, address):
        return struct.unpack("<Q", self.read(address, 8))[0]

    def rights(self, start, end):
        """The rights of all that is mapped from `start` to `end`, and None for a hole."""
        found, at = set(), start
        for low, high, rights, _ in self.maps:
            if low < end and high > start:
                found |= {rights} if low <= at else {None, rights}
                at = high
        return found if at >= end else found | {None}

    def end(self):
        self.memory.close()
        libc.ptrace(PTRACE_KILL, self.id, None, None)
        os.waitpid(self.id, 0)


def check_image(file, it, base):
    check(base % PAGE == 0 and base >= PAGE, f"the base, {base:#x}, is a page's address and not the first one's")
    check(base + file.end <= USER_END, "it ends below 2^48")
    for segment, rights in zip(file.loaded, ("r--p", "r-xp", "rw-p"), strict=True):
        start, size = base + segment["address"], in_pages(segment["size"])
        found = it.rights(start, start + size)
        check(found == {rights}, f"the segment at {segment['address']:#x} has the rights {rights}: {found}")
        stored = file.data[segment["address"] : segment["address"] + segment["stored"]]
        # The zeros can be many, so this looks at the first and the last of them.
        zeros = size - len(stored)
        check(it.read(start, len(stored)) == stored, f"the segment at {segment['address']:#x} holds the file's bytes")
        some = min(zeros, 2**24)
        ends = it.read(start + len(stored), some) + it.read(start + size - some, some)
        check(not any(ends), f"{zeros} zeros follow them")


def check_stack(file, it, base, limit):
    (start, top, rights, _), *more = [each for each in it.maps if each[0] <= it.sp < each[1]]
    check(not more and rights == "rw-p", f"the stack may be read and written: {rights}")
    check(it.sp % 16 == 0 and top <= USER_END, f"SP, {it.sp:#x}, is a multiple of 16, and the stack ends below 2^48")
    check(base + file.end <= start, f"the stack, from {start:#x}, is above the file")
    most = min(limit, LARGEST_STACK)
    check(most <= top, f"{most:#x} bytes fit below the stack's top, {top:#x}")
    lowest = in_pages(max(0, top - most))
    check(it.rights(lowest, start) <= {None}, f"nothing is mapped from {lowest:#x} to the stack at {start:#x}")
    ours = [(base, base + file.end), (start, top)]
    for low, high, _, name in it.maps:
        if not any(first <= low and high <= last for first, last in ours):
            check(name.startswith(("[vdso]", "[vvar")), f"only Linux's own pages are elsewhere: {name} at {low:#x}")
            check(all(high <= first or last <= low for first, last in ours), f"{name} is apart from the others")
    return top


def check_inputs(it, path, arguments, environment, top):
    check(it.word(it.sp) == len(arguments), f"SP points to the number of arguments, {it.word(it.sp)}")
    at = it.sp + 8
    string = it.word(at) if arguments else None
    first = string
    for strings in (arguments, environment):
        for expected in strings:
            check(it.word(at) == string, f"a list has the next string's address, {string:#x}")
            check(it.read(string, len(expected) + 1) == expected + b"\0", f"the string {expected[:20]} is there")
            at, string = at + 8, string + len(expected) + 1
        check(it.word(at) == 0, "a list ends with 0")
        at += 8
    check(at <= first, "the strings are above the lists")
    check(string <= first + MOST_STRINGS, f"the strings take at most 6 MiB: {string - first} bytes")
    check(it.read(string, len(path) + 1) == path + b"\0", "the path follows the last string")
    end = string + len(path) + 1
    check(end < top <= end + PAGE, f"the stack ends {top - end} bytes above it")


def check_start(data, path, arguments, environment, limit, is_aligned):
    file = Executable(data)
    it = Started(path, arguments, environment, limit)
    base = it.pc - file.entry
    if is_aligned:
        check(base % file.align == 0, f"the base, {base:#x}, is a multiple of {file.align:#x}")
    check_image(file, it, base)
    top = check_stack(file, it, base, limit[0] % 2**64)
    # Linux gives a program that is started without any argument an empty one.
    check_inputs(it, path, arguments or [b""], environment, top)
    found = resource.prlimit(it.id, resource.RLIMIT_STACK)
    check(found == limit, f"it has the limits {limit}: {found}")
    check(it.control == 0, f"FPCR is 0: {it.control:#x}")
    it.end()
    return base


def check_most(data, path, hard, is_aligned):
    """Linux counts each string with its zero, the path's too, and 8 bytes for the address of each but the path."""
    if hard != resource.RLIM_INFINITY and hard < 4 * MOST_STRINGS:
        print(f"NOT TRIED: as many strings as Linux takes, since that needs a limit of {4 * MOST_STRINGS}")
        return
    limit = (4 * MOST_STRINGS, hard)  # they may take a quarter of it
    count, rest = divmod(MOST_STRINGS - len(path) - 1, LONGEST_STRING + 8)
    strings = [b"x" * (LONGEST_STRING - 1)] * count + [b"y" * (rest - 9)]
    half = len(strings) // 2
    check_start(data, path, strings[:half], strings[half:], limit, is_aligned)
    try:
        Started(path, strings[:half], [*strings[half:-1], strings[-1] + b"y"], limit).end()
        refusal = None
    except OSError as error:
        refusal = error.errno
    check(refusal == errno.E2BIG, f"Linux takes no byte more than {MOST_STRINGS}: {refusal}")
    print(f"{len(strings)} strings, which with the path and their addresses take {MOST_STRINGS} bytes, and then one byte more")


def check_full_stack(data, path, hard, is_aligned):
    """Arguments that nearly fill a small stack: `lowest_probe` of ../src/Proofs/Stack.antt is above SP then."""
    arguments, small, large = [b"program", b"x" * 60000], 2**16, 2**23
    if hard != resource.RLIM_INFINITY and hard < large:
        print(f"NOT TRIED: a full stack, since that needs a limit of {large}")
        return
    check_start(data, path, arguments, [], (small, hard), is_aligned)
    it = Started(path, arguments, [], (small, hard))
    top = next(high for low, high, _, _ in it.maps if low <= it.sp < high)
    # Linux keeps 8 bytes above the path. The runtime adds 9216 to the path's end, and rounds down to a page.
    probe = (top - 8 + 9216) // PAGE * PAGE - small
    check(probe > it.sp, f"the lowest probe, {top - probe} bytes below the top, is above SP, {top - it.sp} below it")
    print(f"a stack of {small} bytes: SP is {top - it.sp} below the top, the lowest probe {top - probe}")
    it.end()
    for limit, expected in ((small, -signal.SIGTRAP), (large, 0)):
        found = subprocess.run(
            arguments,
            executable=path,
            env={},
            capture_output=True,
            timeout=60,
            preexec_fn=lambda limit=limit: resource.setrlimit(resource.RLIMIT_STACK, (limit, hard)),
        )
        check(found.returncode == expected, f"with a stack of {limit} bytes it ends with {expected}: {found}")
        check(bool(found.stdout) == (expected == 0), f"it says something only if it runs: {found}")
        print(f"a stack of {limit} bytes: the program ends with {found.returncode} and says {found.stdout}")


def main(program):
    data = Path(program).read_bytes()
    own = Executable(data).align
    release = os.uname().release
    aligns = tuple(int(it) for it in release.split(".")[:2]) >= (6, 11)
    print(f"Linux {release}, which {'aligns' if aligns else 'does not align'} an executable by more than a page")
    hard = resource.getrlimit(resource.RLIMIT_STACK)[1]
    limits = [(2**23, hard), (2**16, hard), (2**30, hard), (2**23 + 1, 2**24), (resource.RLIM_INFINITY, hard)]
    # Python has -1 for no limit.
    above = [it for it in limits if hard != resource.RLIM_INFINITY and not all(0 <= part <= hard for part in it)]
    limits = [it for it in limits if it not in above]
    print(f"Limits above the hard one, {hard}, which are left out: {above or 'none'}")
    lists = [
        ([b"program"], []),
        ([], []),
        ([b"", b"two words", b""], [b"A=1", b"", b"no value"]),
        ([b"x" * 3000] * 4, [b"LONGER=" + b"y" * 2000] * 3),
    ]
    started = 0
    with tempfile.TemporaryDirectory() as folder:
        for align in sorted({own, PAGE, 2**16, 2**21, 2**30}):
            asks = data[:ALIGNMENT] + struct.pack("<Q", align) + data[ALIGNMENT + 8 :]
            path = Path(folder, f"aligned-{align}")
            path.write_bytes(asks)
            path.chmod(0o755)
            for limit in limits:
                bases = set()
                for arguments, environment in lists:
                    for _ in range(TIMES):
                        is_aligned = aligns or align == PAGE
                        bases.add(check_start(asks, os.fsencode(path), arguments, environment, limit, is_aligned))
                        started += 1
                print(f"alignment {align:#x}, limits {limit}: {len(bases)} different bases")
        check_most(data, os.fsencode(Path(folder, f"aligned-{own}")), hard, aligns or own == PAGE)
        check_full_stack(data, os.fsencode(Path(folder, f"aligned-{own}")), hard, aligns or own == PAGE)
    check(started > 0, "at least one process was started")
    print(f"{started} starts, {len(failures)} differences")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main(*sys.argv[1:])
