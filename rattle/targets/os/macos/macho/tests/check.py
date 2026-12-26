#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: Linux writes the programs, and macOS runs them.

"""Has the crate write programs that call macOS's library, and has macOS itself run them.

    check.py write WRITER FOLDER    on Linux, with the program of BUILD.bazel and a clang
    check.py run FOLDER             on macOS

A small assembly program is laid out as the linker does it. Some have more code, constants, zeros or functions, since a
file's parts move with those. One calls another library too, and one has as many functions as the table holds. In one the
constants take more pages in memory than in the file, so the entry's place in memory isn't its place in the file.

Each has to start, print, change a variable, find its other memory zero, and get an error number from macOS. `codesign`
has to accept each too, which alone says nothing about whether a file starts.
"""

import struct
import subprocess
import sys
from pathlib import Path

PAGE = 0x4000

SOURCE = """.text
.p2align 2
.space {before}
_start:
  sub sp, sp, #32
  stp x29, x30, [sp]
{other}
  adrp x16, table@PAGE
  add x16, x16, table@PAGEOFF
  ldr x16, [x16, #{write}]
  mov x0, #1
  adr x1, text
  mov x2, #3
  blr x16
  adrp x17, data@PAGE
  add x17, x17, data@PAGEOFF
  ldr x9, [x17]
  add x9, x9, #1
  str x9, [x17]
  cmp x9, #42
  b.ne 1f
  adrp x17, zeros@PAGE
  add x17, x17, zeros@PAGEOFF
  ldur x9, [x17, #-8]
  cbnz x9, 1f
  adrp x16, table@PAGE
  add x16, x16, table@PAGEOFF
  ldr x16, [x16, #{close}]
  mov x0, #-1
  blr x16
  cmn w0, #1
  b.ne 1f
  adrp x16, table@PAGE
  add x16, x16, table@PAGEOFF
  ldr x16, [x16, #{error}]
  blr x16
  ldr w0, [x0]
  b 2f
1: mov x0, #99
2: ldp x29, x30, [sp]
  add sp, sp, #32
  ret
text: .ascii "ok\\n"
.space {after}
.data
data: .quad 41
table: .quad 0
zeros: .quad 0
"""

# A call of another library's function, whose answer has to be a text that starts with 1.
OTHER = """
  adrp x16, table@PAGE
  add x16, x16, table@PAGEOFF
  ldr x16, [x16, #{slot}]
  blr x16
  ldrb w9, [x0]
  cmp w9, #49
  b.ne 1f
"""

BAD_DESCRIPTOR = 9  # macOS's EBADF, which the program ends with

FEW = ["write", "close", "__error"]
MANY = ["read", *FEW[:2], "openat", "fstat", "lseek", "pread", "pwrite", "poll", "kqueue", "kevent", "socket", "bind"]
MANY += ["listen", "accept", "connect", "mmap", "munmap", "__error"]

ZLIB = ("/usr/lib/libz.1.dylib", "zlibVersion")

# Bytes before the code and after it, bytes of constants and how many they take in memory, bytes of zeros, functions, the
# signature's name, and another library with its function.
CASES = [
    (0, 0, 9, 9, 0, FEW, "a", None),
    (0, 0, 0, 0, 1, FEW[::-1], "a-longer-name.with_dots", None),
    (4096, 70000, PAGE, PAGE, 5 * PAGE, MANY, "m", None),
    (65536, 4, PAGE + 1, PAGE + 1, 3, MANY, "edge", None),
    (4, 900000, 200000, 200000, 1 << 30, MANY, "large", None),
    (0, 0, PAGE + 1, PAGE + 1, 0, FEW, "another", ZLIB),
    (0, 0, 9, 3 * PAGE + 1, 0, FEW, "blank", None),
    (0, 0, 9, 9, 0, ["read"] * 2045 + FEW, "full", None),
]


def pages(size):
    return (size + PAGE - 1) // PAGE * PAGE


def assemble(folder, case):
    """The code, linked for its place in the image, where it starts there, and how much memory the variables take."""
    before, after, _, constants, zeros, functions, _, library = case
    slot = {name: 8 * i for i, name in enumerate(functions)}
    source, compiled = folder / "program.S", folder / "program.o"
    other = OTHER.format(slot=8 * len(functions)) if library else ""
    text = SOURCE.format(before=before, after=after, other=other, write=slot["write"], close=slot["close"], error=slot["__error"])
    source.write_text(text, encoding="utf-8")
    subprocess.run(["clang", "--target=arm64-apple-macos15", "-c", source, "-o", compiled], check=True)

    file, at = compiled.read_bytes(), 32
    section = symbols = ()
    for _ in range(struct.unpack_from("<I", file, 16)[0]):
        kind, size = struct.unpack_from("<II", file, at)
        if kind == 0x19:
            section = struct.unpack_from("<QQIIII", file, at + 72 + 32)
        if kind == 2:
            symbols = struct.unpack_from("<IIII", file, at + 8)
        at += size
    code = bytearray(file[section[2] : section[2] + section[1]])
    names = []
    for k in range(symbols[1]):
        name = symbols[2] + struct.unpack_from("<I", file, symbols[0] + 16 * k)[0]
        names.append(file[name : file.index(b"\0", name)].decode())

    start = pages(max(constants, 1))
    data = start + pages(len(code))
    size = 8 + zeros
    table = data + pages(size)
    targets = {"data": data, "table": table, "zeros": table}
    for k in range(section[5]):
        place, about = struct.unpack_from("<II", file, section[4] + 8 * k)
        target = targets[names[about & 0xFFFFFF]]
        word = struct.unpack_from("<I", code, place)[0]
        distance = target // 4096 - (start + place) // 4096
        is_page = about >> 28 == 3  # ARM64_RELOC_PAGE21, and the others here are ARM64_RELOC_PAGEOFF12
        word |= (distance & 3) << 29 | (distance >> 2 & 0x7FFFF) << 5 if is_page else target % 4096 << 10
        struct.pack_into("<I", code, place, word)
    return code, start + before, size


def write(writer, name):
    folder = Path(name).resolve()
    folder.mkdir(parents=True)
    for i, case in enumerate(CASES):
        code, entry, size = assemble(folder, case)
        (folder / "code").write_bytes(code)
        library, *function = case[7] or "-"
        words = [folder / f"program{i}", folder / "code", entry, case[2], case[3], size, case[6], library]
        words += [*case[5], *function]
        subprocess.run([Path(writer).resolve(), *map(str, words)], check=True)
    for left in ("code", "program.S", "program.o"):
        (folder / left).unlink()


def run(name):
    wrong = 0
    for i, case in enumerate(CASES):
        program = Path(name).resolve() / f"program{i}"
        program.chmod(0o755)
        ran = subprocess.run([program], capture_output=True, timeout=60)
        signed = subprocess.run(["codesign", "-v", "--strict", program], capture_output=True, text=True)
        is_right = (ran.returncode, ran.stdout) == (BAD_DESCRIPTOR, b"ok\n") and signed.returncode == 0
        wrong += not is_right
        print("ok" if is_right else f"FAILED: {ran}, codesign: {signed.stderr}", *case[:5], case[6])
    print(f"{len(CASES)} programs, {wrong} wrong")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    {"write": write, "run": run}[sys.argv[1]](*sys.argv[2:])
