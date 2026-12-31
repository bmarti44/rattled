#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""packs.py: what trial 453 does with the files that AnTT keeps of checked modules, and with its packs of records.

spoil FOLDER            gives each module's file another build in its header. AnTT then finds the file, can't use it, and checks the
                        module again. It makes records only for modules that had a file, so it makes them for all.
sizes FOLDER            files and bytes: of checked modules, and of packs of records
same ONE TWO            compares the files of checked modules in two folders
lists FOLDER NAME       each record that declares something with NAME in its name, and which reads it lists about NAME elsewhere
stale ERRORS NAME       of what AnTT said with ANTT_CACHE_DEBUG=1, the read for which it didn't reuse the record of NAME's proof
lack FOLDER NAME WHICH  takes reads out of those records' lists: `all`, or only the one that `stale` gave. The pack gets a new
                        checksum, so AnTT can't tell that it is another one.

A pack's form is that of FORMAT 28 in antt/crates/antt-elab/src/records.rs.
"""

import filecmp
import json
import re
import sys
from pathlib import Path

KINDS = dict(zip((0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15), """scope interface body shared-constructor name-taken module-named
    standing brought named header-brings rests-on instances begins-a-path entails""".split()))  # fmt: skip
MASK = (1 << 64) - 1
P1, P2, P3, P4, P5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261


def rotated(x, by):
    return (x << by | x >> 64 - by) & MASK


def xxh64(data):
    def mixed(acc, word):
        return rotated(acc + word * P2 & MASK, 31) * P1 & MASK

    size, at = len(data), 0
    if size >= 32:
        lanes = [P1 + P2 & MASK, P2, 0, -P1 & MASK]
        words = memoryview(data[: size // 32 * 32]).cast("Q")
        for i in range(0, len(words), 4):
            for lane in range(4):
                lanes[lane] = rotated(lanes[lane] + words[i + lane] * P2 & MASK, 31) * P1 & MASK
        at = size // 32 * 32
        acc = sum(rotated(it, by) for it, by in zip(lanes, (1, 7, 12, 18))) & MASK
        for it in lanes:
            acc = (acc ^ mixed(0, it)) * P1 + P4 & MASK
    else:
        acc = P5
    acc = acc + size & MASK
    while at + 8 <= size:
        acc = rotated(acc ^ mixed(0, int.from_bytes(data[at : at + 8], "little")), 27) * P1 + P4 & MASK
        at += 8
    if at + 4 <= size:
        acc = rotated(acc ^ int.from_bytes(data[at : at + 4], "little") * P1 & MASK, 23) * P2 + P3 & MASK
        at += 4
    for byte in data[at:]:
        acc = rotated(acc ^ byte * P5 & MASK, 11) * P1 & MASK
    acc = (acc ^ acc >> 33) * P2 & MASK
    acc = (acc ^ acc >> 29) * P3 & MASK
    return acc ^ acc >> 32


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, count):
        self.at += count
        assert self.at <= len(self.data)
        return self.data[self.at - count : self.at]

    def uint(self):
        value = shift = 0
        while True:
            byte = self.take(1)[0]
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    def bytes(self):
        return self.take(self.uint())


def uint(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out) + bytes([value])


def without_pieces(name):
    """A large module is divided, and what AnTT says about it has the name of the whole."""
    return re.sub(r"\.piece'\d+", "", name)


def counted(data):
    return uint(len(data)) + data


class Pack:
    def __init__(self, file):
        data = file.read_bytes()
        mark = data.index(b"\n--@ body ") + 1
        start = data.index(b"\n", mark) + 1
        self.file, self.data = file, data
        self.head = [it for it in data[:mark].splitlines(True) if not it.startswith(b"--@ digest ")]
        self.module = next(it.split()[2].decode() for it in self.head if it.startswith(b"--@ module "))
        assert self.head[0] == b"--@ antt-records 28\n", f"{file}: {self.head[0]}"
        r = Reader(data[start:])
        self.magic = r.take(4)
        self.names = [r.bytes() for _ in range(r.uint())]
        self.reads = [(r.take(1)[0], r.uint(), r.take(32)) for _ in range(r.uint())]
        self.records = [
            [r.take(32), r.uint(), [r.uint() for _ in range(r.uint())], r.bytes(), r.bytes(), r.bytes()] for _ in range(r.uint())
        ]
        assert r.at == len(r.data), file

    def encoded(self):
        body = [self.magic, uint(len(self.names)), *map(counted, self.names), uint(len(self.reads))]
        body += [bytes([kind]) + uint(name) + digest for kind, name, digest in self.reads]
        body.append(uint(len(self.records)))
        for key, hit, reads, *rest in self.records:
            body += [key, uint(hit), uint(len(reads)), *map(uint, reads), *map(counted, rest)]
        body = b"".join(body)
        head, tail = b"".join(self.head), b"--@ body %d\n" % len(body)
        return head + b"--@ digest xxh64:%016x\n" % xxh64(head + tail + body) + tail + body

    def named(self, read):
        kind, name, _ = self.reads[read]
        return f"{KINDS[kind]} {self.names[name].decode()}"


def checked_in(folder):
    return sorted(it for it in folder.rglob("*.oantt") if it.is_file() and "records" not in it.relative_to(folder).parts)


def packs_in(folder):
    return sorted((folder / "records").rglob("*.decls.oantt"))


def about(folder, name):
    """Each pack with the records that declare something of this name, each with its declared names, and with its list's places of
    reads about the name that aren't about what the record itself declares."""
    for file in packs_in(folder):
        if name.encode() not in file.read_bytes():
            continue
        pack = Pack(file)
        assert pack.encoded() == pack.data, f"{file} isn't written again as it was"
        for number, (_, _, reads, _, rows, report) in enumerate(pack.records):
            declared = sorted(declares(json.loads(report)))
            if any(name in it for it in declared):
                places = [at for at, it in enumerate(reads) if name in pack.named(it)]
                yield pack, number, declared, places


def declares(report):
    return {it["name"] for it in report if isinstance(it, dict) and "name" in it} if isinstance(report, list) else set()


def main():
    what, folder, *rest = sys.argv[1], Path(sys.argv[2]), *sys.argv[3:]
    if what == "spoil":
        files = checked_in(folder)
        for file in files:
            data = file.read_bytes()
            start = data.index(b"\n--@ kernel ") + 1
            file.write_bytes(data[:start] + b"--@ kernel spoiled" + data[data.index(b"\n", start) :])
        print(f"{len(files)} files of another build in {folder.name}")
    elif what == "sizes":
        for kind, files in (("checked", checked_in(folder)), ("records", packs_in(folder))):
            print(f"{folder.name} {kind}: {len(files)} files, {sum(it.stat().st_size for it in files)} bytes")
    elif what == "same":
        one, two = ({it.relative_to(root): it for it in checked_in(root)} for root in (folder, Path(rest[0])))
        other = [str(it) for it in sorted(one.keys() & two.keys()) if not filecmp.cmp(one[it], two[it], shallow=False)]
        print(f"{folder.name}: {len(one)} and {len(two)} files, {len(one.keys() ^ two.keys())} only in one, {len(other)} differ {other[:5]}")
        sys.exit(1 if other or one.keys() ^ two.keys() else 0)
    elif what == "stale":
        words = {"how": "scope", "the type of": "interface", "the body of": "body"}
        said = re.compile(rf"antt: cache: (\S*-(?:answers|proofs)\S*): {re.escape(rest[0])}: not reused — ({'|'.join(words)}) `([^`]+)`")
        found = [it for line in folder.read_text(encoding="utf-8", errors="replace").splitlines() if (it := said.match(line))]
        if not found:
            sys.exit(f"AnTT gave no stale read of {rest[0]}'s proof")
        print(without_pieces(f"{found[0][1]} {words[found[0][2]]} {found[0][3]}"))
    elif what in ("lists", "lack"):
        number, changed = 0, []
        for pack, record, declared, places in about(folder, rest[0]):
            gone = []
            for at in places:
                read = pack.named(pack.records[record][2][at])
                taken = what == "lack" and rest[1] in ("all", without_pieces(f"{pack.module} {read}"))
                print(f"{number} {'TAKEN OUT ' if taken else ''}{pack.module}: {', '.join(declared)} | {read}")
                gone += [at] if taken else []
                number += 1
            if gone:
                pack.records[record][2] = [it for at, it in enumerate(pack.records[record][2]) if at not in gone]
                changed.append(pack)
                pack.file.write_bytes(pack.encoded())
        print(f"{number} reads, {len(changed)} records changed")
        sys.exit(what == "lack" and not changed)
    else:
        sys.exit(f"no {what}")


main()
