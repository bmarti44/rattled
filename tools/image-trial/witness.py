# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Control only. Rebuild all outputs from scratch at a common stamp.

Never change a timed program or an output. One scratch copy of each candidate
differs solely in the GNU build ID and, when cfgs differ, the source stamp. Its
Bazel base starts empty, is destroyed after comparison and supplies no other run.
"""

import hashlib
import json
import re
import struct
import sys
from collections import Counter
from pathlib import Path

from compare import actions, digest, sample, write


def tally(path):
    total = Counter()
    with path.open("rb") as f:

        def take(n):
            data = f.read(n)
            if len(data) != n:
                raise ValueError("truncated input")
            return data

        def number():
            return int.from_bytes(take(8), "little")

        while tag := f.read(1):
            k = number()
            arg = number()
            if tag == b"K":
                total["sessions"] += 1
            elif tag == b"D":
                total["doors"] += 1
            elif tag == b"X":
                src, reply = number(), number()
                stood = take(1)
                if stood not in (b"\0", b"\1"):
                    raise ValueError("bad status")
                take(src)
                data = take(reply)
                total["questions"] += 1
                total["input_bytes"] += src
                total["answer_bytes"] += reply
                total["status_" + str(data[0] if data else "empty")] += 1
            else:
                raise ValueError(f"bad event {tag!r}, {k} {arg}")
    if not min(total[k] for k in ("sessions", "doors", "questions", "input_bytes", "answer_bytes")):
        raise ValueError("no complete exercise")
    return total


def need(ok, message):
    if not ok:
        raise ValueError(message)


def note(data):
    need(data[:6] == b"\x7fELF\x02\x01", "expected little-endian ELF64")
    (table,) = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    need(56 <= size <= 256 and table + count * size <= len(data), "bad program headers")
    found = set()
    for i in range(count):
        kind, _, at, _, _, length, _, align = struct.unpack_from("<IIQQQQQQ", data, table + size * i)
        if kind != 4:
            continue
        end = at + length
        need(end <= len(data) and length <= 65536, "bad note segment")
        for k in [4, 8] if align == 8 else [4]:
            pos = at
            while pos + 12 <= end:
                n, m, tag = struct.unpack_from("<III", data, pos)
                start = pos + 12 + ((n + k - 1) // k) * k
                if tag == 3 and n == 4 and data[pos + 12 : pos + 16] == b"GNU\0" and start + m <= end:
                    need(m in (8, 20), "unexpected build ID length")
                    found.add((start, m))
                pos = start + ((m + k - 1) // k) * k
    need(len(found) == 1, f"expected exactly one build ID, got {found}")
    return found.pop()


def source_control(a, b, old, new):
    x, y = [(d / "source").read_bytes().strip() for d in (a, b)]
    need(all(re.fullmatch(b"[a-f0-9]{64}", s) for s in [x, y]), "bad source stamp")
    need(old.find(x) == old.rfind(x) >= 0 and new.find(y) == new.rfind(y) >= 0, "expected unique build-script source stamps")
    if x == y:
        return new, []
    return new.replace(y, x), [new.index(y)]


def controlled(reference, candidate, result):
    old = reference.read_bytes()
    new = candidate.read_bytes()
    a, n = note(old)
    b, m = note(new)
    need(n == m and old[a : a + n] != new[b : b + m], "missing change of build ID")
    original = new[b : b + m]
    new, offsets = source_control(reference.parent, candidate.parent, old, new)
    need(new[b : b + m] == original, "stamp overlaps note")
    with result.open("xb") as f:
        f.write(new[:b])
        f.write(old[a : a + n])
        f.write(new[b + m :])
    got = result.read_bytes()
    need(
        got != old and got[:b] == new[:b] and got[b + n :] == new[b + n :] and got[b : b + n] == old[a : a + n],
        "control differs outside the stamps or programs differ only in stamps",
    )
    result.chmod(0o700)
    return dict(
        offset=b,
        length=n,
        real=original.hex(),
        control=old[a : a + n].hex(),
        source_offsets=offsets,
        sha256=hashlib.sha256(got).hexdigest(),
    )


def manifest(root, commands):
    records = {}
    for name, (args, _) in commands.items():
        records[name] = {}
        for i, arg in enumerate(args):
            if arg != "--output":
                continue
            path = root / args[i + 1]
            need(path.exists(), str(path))
            for item in sorted(path.parent.glob(path.name + "*")):
                for leaf in sorted(item.rglob("*")) if item.is_dir() else [item]:
                    if leaf.is_file():
                        records[name][str(leaf.relative_to(root))] = digest(leaf)
        need(any(k.endswith(".oantt") for k in records[name]), "no modules for " + name)
    return records


def inspect(work, out, arm):
    root = work / arm
    commands = actions(json.loads((root / "actions.json").read_bytes()))
    data = manifest(root / "base/execroot/_main", commands)
    write(out / f"{arm}-outputs.json", data)
    if arm == "A":
        return
    need(commands == actions(json.loads((work / "A/actions.json").read_bytes())), f"commands differ in {arm}")
    other = json.loads((out / "A-outputs.json").read_bytes())
    diff = {}
    for name, files in other.items():
        made = data[name]
        bad = [s for s in files.keys() | made.keys() if files.get(s) != made.get(s)]
        diff[name] = dict(unequal=len(bad), examples=sorted(bad)[:4])
    write(out / f"{arm}-diff.json", diff)
    if arm == "control":
        need(other == data, "a file differs even with a common stamp")
        print("same stamp: all", sum(map(len, data.values())), "outputs equal")


def record(work):
    # Rebuild the logic and core contracts with the recorder itself. Nothing it writes goes back into Bazel.
    root = work / "A/base/execroot/_main"
    commands = actions(json.loads((work / "A/actions.json").read_bytes()))
    folder = work / "record"
    here = folder / "own"
    here.mkdir()
    for label in ("logic", "core", "small"):
        args, env = commands[label]
        args = args.copy()
        for i, word in enumerate(args):
            if word in ("--output", "--checked-logic", "--contracts"):
                args[i + 1] = str(here / Path(args[i + 1]).name)
                if word != "--output":
                    need(Path(args[i + 1]).exists(), args[i + 1])
        if label == "logic":
            (here / "checked_logic.logic").mkdir()
        if label == "small":
            env = dict(env, ENGINE_WRITE=str(folder / "frames"))
        sample([folder / "rattle", *args], root, env, folder / "log")
    need((here / "reports.theorem").stat().st_size > 0, "no recorded theorem")
    counts = tally(folder / "frames")
    write(out / "frames.json", counts)
    print(counts)


if __name__ == "__main__":
    mode, where, report, *tail = sys.argv[1:]
    work, out = Path(where), Path(report)
    if mode == "record":
        record(work)
    elif mode == "copy":
        dest = work / "control"
        dest.mkdir()
        write(out / "control.json-id", controlled(work / "A/rattle", work / tail[0] / "rattle", dest / "rattle"))
    elif mode == "inspect":
        inspect(work, out, *tail)
    else:
        raise ValueError(mode)
