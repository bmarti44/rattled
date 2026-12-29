"""bytes.py A B: which parts of two Mach-O programs differ. Ends with 1 if anything but the identifier and the signature does."""
import struct, sys

def parts(path):
    data = open(path, "rb").read()
    magic, _, _, _, count, _, _, _ = struct.unpack_from("<8I", data)
    assert magic == 0xFEEDFACF, path
    found, at = [], 32
    for _ in range(count):
        command, size = struct.unpack_from("<2I", data, at)
        if command == 0x1B:
            found.append((at + 8, at + 24, "LC_UUID"))
        if command == 0x1D:
            start, length = struct.unpack_from("<2I", data, at + 8)
            found.append((start, start + length, "the signature"))
        if command == 0x19:
            for number in range(struct.unpack_from("<I", data, at + 64)[0]):
                section = at + 72 + 80 * number
                name = data[section:section + 16].rstrip(b"\0").decode()
                start, length = struct.unpack_from("<I", data, section + 48)[0], struct.unpack_from("<Q", data, section + 40)[0]
                if start:
                    found.append((start, start + length, name))
        at += size
    return data, found

(a, places), (b, others) = map(parts, sys.argv[1:3])
print(f"{sys.argv[1]}: {len(a)} and {len(b)} bytes, and the parts lie {'the same' if places == others else 'OTHERWISE'}")
counts = {}
for at in (it for it in range(min(len(a), len(b))) if a[it] != b[it]):
    name = next((it[2] for it in places if it[0] <= at < it[1]), "elsewhere")
    counts[name] = counts.get(name, 0) + 1
print("bytes that differ:", counts or "none")
sys.exit(len(a) != len(b) or places != others or bool(set(counts) - {"LC_UUID", "the signature"}))
