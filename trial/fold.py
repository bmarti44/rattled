"""Folds what `perf script -F tid,ip,sym` prints: FILE gets a line for each stack, outermost call first, with its count. Prints
which functions the time was in, with all that they called and by themselves.
"""
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

import re
import subprocess
import sys
from collections import Counter

stacks, frames = Counter(), []
for line in sys.stdin:
    words = line.split(None, 1)
    if not line.strip():
        if frames:
            stacks[tuple(reversed(frames))] += 1
        frames = []
    elif line[0].isspace() and len(words) == 2 and re.fullmatch("[0-9a-f]+", words[0]):
        frames.append(words[1].strip())
if frames:
    stacks[tuple(reversed(frames))] += 1
names = sorted({name for stack in stacks for name in stack})
plain = subprocess.run(["c++filt"], input="\n".join(names), stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()
assert len(plain) == len(names)
short = {name: re.sub(r"\[[0-9a-f]{16}\]|::h[0-9a-f]{16}$", "", other).replace(";", ",") for name, other in zip(names, plain)}
whole, own = Counter(), Counter()
with open(sys.argv[1], "w", encoding="utf-8") as file:
    for stack, count in stacks.most_common():
        stack = [short[name] for name in stack]
        file.write(";".join(stack) + f" {count}\n")
        own[stack[-1]] += count
        whole.update(dict.fromkeys(stack, count))
total = sum(own.values()) or 1
print(f"{total} looks, about {total / 199:.0f} s of processor time")
for what, counts, rows in (("by themselves", own, 30), ("with all that they call", whole, 250)):
    print(f"-- {what}")
    for name, count in counts.most_common(rows):
        print(f"{100 * count / total:6.1f}%  {name[:200]}")
