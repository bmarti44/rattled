"""forms.py FILE...: which loads, calls of Linux and compare-and-swaps are in the code of programs for ARM64, and which of
them have their barrier."""
import struct, sys
from collections import Counter

ALL, LOADS, SVC = 0xD5033BBF, 0xD50339BF, 0xD4000001

def code(file):
    data = open(file, "rb").read()
    if data[:4] != b"\x7fELF" or data[18] != 183:
        return
    at, size, count = struct.unpack_from("<Q", data, 32)[0], *struct.unpack_from("<HH", data, 54)
    for n in range(count):
        kind, flags, offset, address, _, length = struct.unpack_from("<IIQQQQ", data, at + n * size)
        if kind == 1 and flags & 1:
            length -= length % 4
            yield address, struct.unpack_from(f"<{length // 4}I", data, offset)

def is_plain_load(w):
    return any((w & mask) == value for mask, value in [
        (0x3F400000, 0x39400000), (0x3F600000, 0x38400000), (0x3F600C00, 0x38600800),  # a register
        (0x3F400000, 0x3D400000), (0x3F600000, 0x3C400000), (0x3F600C00, 0x3C600800),  # a vector
        (0x3E400000, 0x28400000), (0x3E400000, 0x2C400000),  # a pair
    ])

total, others = Counter(), Counter()
for file in sys.argv[1:]:
    seen = Counter()
    for address, words in code(file):
        for i, w in enumerate(words):
            before, after = words[i - 1] if i else 0, words[i + 1] if i + 1 < len(words) else 0
            if w == SVC:
                sides = f"{'barrier' if before == ALL else 'NOTHING'} before, {'barrier' if after == ALL else 'NOTHING'} behind"
                seen["svc: " + sides] += 1
                if before != ALL or after != ALL:
                    others[f"svc between {before:08X} and {after:08X}"] += 1
            elif w & 0x3FE00C00 == 0x19400000:
                seen["LDAPUR"] += 1
            elif w & 0x3FFFFC00 == 0x08DFFC00:
                seen["LDAR"] += 1
            elif w & 0x3FE0FC00 == 0x08E0FC00:
                seen["casal, " + ("barrier" if before == ALL else "NOTHING") + " before"] += 1
            elif is_plain_load(w):
                seen["plain load, " + ("barrier" if after in (LOADS, ALL) else "NOTHING") + " behind"] += 1
                if after not in (LOADS, ALL):
                    others[f"load {w:08X}, then {after:08X}"] += 1
    if seen:
        print("FORMS", file, dict(sorted(seen.items())))
        total += seen
print("FORMS of all", dict(sorted(total.items())))
for what, count in others.most_common(40):
    print("FORMS without a barrier:", count, what)
