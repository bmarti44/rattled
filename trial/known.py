# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""known.py FILE: whether keep.c kept the crasher's memory to the end, and the values that sig.c put in the vector registers of its
crashed thread and of another one."""
import sys

with open(sys.argv[1], "rb") as file:
    head = file.read(1 << 20).split(b"\nmemory\n")[0].decode().splitlines()
    file.seek(-4, 2)
    ends = file.read() == b"end\n"


def vectors(line):
    words = line.split()
    return {name: value for name, value in zip(words[1::2], words[2::2]) if name.startswith("v")}


def expected(thread):
    return {f"v{index}": f"{thread << 32 | index:016x}{1 << 60 | thread << 32 | index:016x}" for index in range(32)}


crashed = [vectors(line) for line in head if line.startswith("crashed-vectors ")]
others = [vectors(line) for line in head if line.startswith("other-vectors ")]
found = {
    "all memory": ends,
    "the crashed thread's vector registers": crashed == [expected(1)],
    "another thread's vector registers": others.count(expected(2)) == 1,
}
for name, is_right in found.items():
    print(f"{name}: {'kept' if is_right else 'NOT KEPT'}")
sys.exit(not all(found.values()))
