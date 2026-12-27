#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Starts a program on machines that lack something it needs, on ARM64: ../runtime/src/checks.rt has to refuse them.

starting.py FOLDER [ordered]

FOLDER is from compile.py, of the part that has PROGRAM, and `ordered` says that its compiler has
`--define=loads=ordered`. A program reads what its processor has, and how large a page is, from the words that Linux
puts above its first stack pointer. This stops the program before its first instruction and changes them.
"""

import ctypes
import os
import struct
import subprocess
import sys
from pathlib import Path

PROGRAM = "targets/aarch64-linux/tests/hello/hello.baseline"

PTRACE_TRACEME, PTRACE_DETACH, PTRACE_GETREGSET, NT_PRSTATUS = 0, 17, 0x4204, 1
AT_PAGESZ, AT_HWCAP = 6, 16
ATOMICS, FLAGM, ILRCPC = 1 << 8, 1 << 27, 1 << 26

LACKS = "this program needs a processor with ARM64's atomic instructions (LSE) and flag instructions (FlagM)\n"
LACKS_ORDERED = LACKS.replace(" and flag instructions (FlagM)", ", flag instructions (FlagM) and ordered loads (LRCPC2)")
PAGES = "this program needs a system whose pages have 4 KiB\n"

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long


def ptrace(request, process, address=None, data=None):
    if libc.ptrace(request, process, address, data) == -1:
        raise OSError(ctypes.get_errno(), "ptrace")


class Vector(ctypes.Structure):
    _fields_ = (("base", ctypes.c_void_p), ("length", ctypes.c_size_t))


def stack_pointer(process):
    registers = (ctypes.c_uint64 * 34)()  # x0 to x30, sp, pc and the flags
    vector = Vector(ctypes.addressof(registers), ctypes.sizeof(registers))
    ptrace(PTRACE_GETREGSET, process, NT_PRSTATUS, ctypes.addressof(vector))
    return registers[31]


def change(process, key, new):
    """Changes the value that Linux gave for this key."""
    with open(f"/proc/{process}/mem", "r+b", buffering=0) as memory:
        place = stack_pointer(process)

        def word():
            nonlocal place
            memory.seek(place)
            place += 8
            return struct.unpack("<Q", memory.read(8))[0]

        word()  # how many arguments there are
        for _ in ("the arguments", "the environment"):
            while word():
                pass
        while found := word():
            value = word()
            if found == key:
                memory.seek(place - 8)
                memory.write(struct.pack("<Q", new(value)))
                return
    raise LookupError(key)


def start(program, key, new):
    """What the program does if Linux gives it another value for this key."""
    child = subprocess.Popen(
        [program],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        preexec_fn=lambda: ptrace(PTRACE_TRACEME, 0),
    )
    os.waitid(os.P_PID, child.pid, os.WSTOPPED)
    change(child.pid, key, new)
    ptrace(PTRACE_DETACH, child.pid)
    output, errors = child.communicate(timeout=60)
    return child.returncode, output, errors


def main(folder, loads="plain"):
    is_ordered = {"plain": False, "ordered": True}[loads]
    needed, lacks = (ATOMICS | FLAGM | ILRCPC, LACKS_ORDERED) if is_ordered else (ATOMICS | FLAGM, LACKS)
    program = Path(folder).resolve() / PROGRAM
    program.chmod(0o755)
    starts = (0, "Hello from Rattled\n", "")
    cases = [
        ("as it is", AT_HWCAP, lambda it: it, starts),
        ("with only what it needs", AT_HWCAP, lambda _: needed, starts),
        ("without LSE", AT_HWCAP, lambda it: it & ~ATOMICS, (127, "", lacks)),
        ("without FlagM", AT_HWCAP, lambda it: it & ~FLAGM, (127, "", lacks)),
        ("without LRCPC2", AT_HWCAP, lambda it: it & ~ILRCPC, (127, "", lacks) if is_ordered else starts),
        ("with pages of 16 KiB", AT_PAGESZ, lambda _: 1 << 14, (127, "", PAGES)),
        ("with pages of 64 KiB", AT_PAGESZ, lambda _: 1 << 16, (127, "", PAGES)),
    ]
    failed = 0
    for name, key, new, expected in cases:
        found = start(program, key, new)
        failed += found != expected
        print("ok" if found == expected else f"FAILED: expected {expected}, got {found}:", name)
    sys.exit(bool(failed))


if __name__ == "__main__":
    main(*sys.argv[1:])
