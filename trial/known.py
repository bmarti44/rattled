# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What a file of keep.c has, for the crasher sig.c: whether it goes to the end, and the values that sig.c put in the vector registers of
its crashed thread and of another one."""
from pathlib import Path


def vectors(line):
    words = line.split()
    return {name: value for name, value in zip(words[1::2], words[2::2]) if name.startswith("v")}


def expected(thread):
    return {f"v{index}": f"{thread << 32 | index:016x}{1 << 60 | thread << 32 | index:016x}" for index in range(32)}


def ends(path):
    """`still dead` or `in use` for the crash's address, `complete` from trial 3's library, or nothing if the file has no end."""
    with open(path, "rb") as file:
        file.seek(max(0, Path(path).stat().st_size - 64))
        last = file.read()
    for it in ("still dead", "in use"):
        if last.endswith(f"address {it}\nend\n".encode()):
            return it
    return "complete" if last.endswith(b"end\n") else ""


def missing(path, knows_registers=True):
    """What isn't in the file."""
    with open(path, "rb") as file:
        head, found, _ = file.read(4 << 20).partition(b"\nmemory\n")
    head = head.decode(errors="replace").splitlines()
    crashed = [vectors(line) for line in head if line.startswith("crashed-vectors ")]
    others = [vectors(line) for line in head if line.startswith("other-vectors ")]
    wrong = [] if found and ends(path) else ["the end"]
    if knows_registers and crashed != [expected(1)]:
        wrong.append("the crashed thread's vector registers")
    if others.count(expected(2)) != 1:
        wrong.append("another thread's vector registers")
    if sum(line.startswith("image ") for line in head) < 3:
        wrong.append("the files in memory")
    return wrong


def is_mapped(path):
    """Whether the crash's address lies in a region of the file, which is the memory as it was at the end."""
    with open(path, "rb") as file:
        head = b""
        while not head.endswith(b"\nmemory\n"):
            line = file.readline()
            if not line:
                return None
            head += line
        address = int(head.split(b"address ", 1)[1].split()[0], 16)
        while True:
            line = file.readline()
            if not line or line.startswith((b"address", b"end")):
                return False
            start, size, kept = (int(it, 16) for it in line.split()[:3])
            if start <= address < start + size:
                return True
            file.seek(kept, 1)
