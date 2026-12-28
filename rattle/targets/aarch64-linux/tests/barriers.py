#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Sees that programs for ARM64 Linux have each barrier that a compiler with ordered loads writes.

barriers.py FILE...

No run shows all of them: on a Neoverse N2 our tests pass without the one before a `casal`, or without those around an `svc`.
This reads each word in a function:

- A load is an `LDAPUR` or another that acquires, or `DMB ISHLD` is the next word.
- `DMB ISH` is the word before each `casal`, and the one before and the one after each `svc`.

What isn't an instruction is known by its place and not by its looks. A function's tables lie behind it. Inside it are the
distances of far jumps and calls, and the runtime's texts. A word counts as one of those only because of the code that reads
it or makes its address. The last line says how many there are.

Four loads may be plain, those of the check with which a program without proofs starts (../runtime/src/checks.rt). It runs
before there is a second thread, and may not use what the processor could lack.
"""

import struct
import sys
from collections import Counter
from pathlib import Path

AFTER_ALL, AFTER_LOADS = 0xD503_3BBF, 0xD503_39BF
SVC = 0xD400_0001
# `mov x7, sp` begins that check, and these are its loads: `ldur x0, [x7]` three times, and `ldur x1, [x7, #8]`.
CHECK, ITS_LOADS = 0x9100_03E7, [0xF840_00E0, 0xF840_00E0, 0xF840_00E0, 0xF840_80E1]
FUNCTION, SYMBOLS = 2, 2  # ELF's numbers
# `adr x16` to the word behind the distance, `ldrsw x17` of it and an `add`. Then a jump there, or one over the distance.
TO_A_DISTANCE, ADD = (0x1000_00B0, 0x9800_0071), 0x8B11_0200
JUMP, OVER_IT = 0xD61F_0200, 0x1400_0002
# The same for a call, which also puts x16 on the stack, to return to: `str x16, [x4, #-8]!` and `br x17`.
CALL = (0x1000_00D0, 0x9800_0091, 0x8B11_0211, 0xF81F_8C90, 0xD61F_0220)


def functions(data):
    """The name of each function, its address and its words. Nothing for a file that our linker didn't make for ARM64."""
    if data[:4] != b"\x7fELF" or data[18] != 183:
        return
    table, count, names = struct.unpack_from("<Q", data, 40)[0], *struct.unpack_from("<HH", data, 60)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, table + 64 * n) for n in range(count)]

    def text(section, at):
        start = sections[section][4] + at
        return data[start : data.index(b"\0", start)].decode()

    if ".bss.tables" not in [text(names, it[0]) for it in sections]:
        return
    for _, kind, _, _, start, size, strings, *_ in sections:
        for at in range(start, start + size, 24) if kind == SYMBOLS else ():
            name, info, _, section, address, length = struct.unpack_from("<IBBHQQ", data, at)
            if info & 15 == FUNCTION:
                offset = address - sections[section][3] + sections[section][4]
                yield text(strings, name), address, struct.unpack_from(f"<{length // 4}I", data, offset)


def text_at(words, at):
    """How many words the text has that begins there and ends with a line's end or a null, or 0 if there is none."""
    all_bytes = b"".join(it.to_bytes(4, "little") for it in words[at : at + 256])  # each text is far shorter
    end = next((n for n, it in enumerate(all_bytes) if not 32 <= it < 127), None)
    return end // 4 + 1 if end and end >= 8 and all_bytes[end] in b"\n\0" else 0


def distance_at(words, at):
    """The place of the distance that the code there reads, and whether it makes an address with it. None for other code.

    These are the sequences of `relative_words` (../../cpu/arm64/assembler/src/encode.rt), all of whose words count. The
    distance is behind a branch, so nothing runs it.
    """
    code = words[at : at + 5]
    if code == CALL:
        return at + 5, False
    if len(code) == 5 and code[:2] == TO_A_DISTANCE and code[2] & ~31 == ADD and code[3] in (JUMP, OVER_IT):
        return at + 4, code[3] == OVER_IT
    return None


def no_code(words):
    """The places of the words that are no instructions: of distances, and of texts."""
    distances, texts = set(), set()
    for at in range(len(words)):
        if at in texts or at in distances or not (found := distance_at(words, at)):
            continue
        place, is_address = found
        if place >= len(words):
            continue
        distances.add(place)
        if is_address:
            target = place + 1 + struct.unpack("<i", struct.pack("<I", words[place]))[0] // 4
            if place < target < len(words):
                texts.update(range(target, target + text_at(words, target)))
    return distances, texts


def is_plain_load(word):
    kind = word >> 22 & 3
    if word & 0x3A00_0000 == 0x3800_0000:  # one register, and the atomic updates
        if word & 0x0520_0C00 == 0x0020_0000:
            return kind < 2  # it doesn't acquire
        return kind != 0 and not (word >> 26 & 1 and kind == 2)
    if word & 0x3A00_0000 == 0x2800_0000:  # a pair
        return kind & 1 == 1
    return word & 0x3F40_8000 == 0x0840_0000  # an exclusive one


def look(file):
    """How many of each kind the file has, and what lacks its barrier."""
    seen, bad = Counter(), []
    for name, address, words in functions(file.read_bytes()):
        distances, texts = no_code(words)
        skipped = distances | texts
        seen["distance"] += len(distances)
        seen["word of text"] += len(texts)
        own = []
        if name == "_start" and CHECK in words:
            loads = [at for at in range(words.index(CHECK), len(words)) if at not in skipped and is_plain_load(words[at])]
            own = loads[: len(ITS_LOADS)]
            if [words[at] for at in own] != ITS_LOADS:
                own = []
        for at, word in enumerate(words):
            if at in skipped:
                continue
            before, after = (words[it] if 0 <= it < len(words) else None for it in (at - 1, at + 1))
            if word == SVC:
                kind, is_right = "svc", before == after == AFTER_ALL
            elif word & 0x3FE0_FC00 == 0x08E0_FC00:
                kind, is_right = "casal", before == AFTER_ALL
            elif word & 0x3FE0_0C00 == 0x1940_0000:
                kind, is_right = "LDAPUR", True
            elif at in own:
                kind, is_right = "load of the first check", True
            elif is_plain_load(word):
                kind, is_right = "load with a barrier", after == AFTER_LOADS
            else:
                continue
            seen[kind] += 1
            if not is_right:
                bad.append(f"{file}: `{name}` has {word:08X} at {address + 4 * at:x} without its barrier")
    return seen, bad


def main(files):
    total, bad, others = Counter(), [], []
    for file in files:
        seen, wrong = look(Path(file))
        total += seen
        bad += wrong
        others += [] if +seen else [file]
    print(f"{len(files) - len(others)} programs with " + ", ".join(f"{count} {kind}" for kind, count in sorted(total.items())))
    print("\n".join([f"not one of ours: {file}" for file in others] + bad[:20]))
    if bad:
        print(f"error: {len(bad)} barriers are missing")
    if lost := {"LDAPUR", "casal", "svc"} - total.keys():
        print(f"error: none of these programs has a {min(lost)}, so this shows nothing")
    return bool(bad or lost)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
