"""compare.py OLD NEW: how many files of each stage are the same in two builds."""
import collections, hashlib, sys
from pathlib import Path

old, new = Path(sys.argv[1]), Path(sys.argv[2])
hashed = lambda path: hashlib.sha256(path.read_bytes()).digest()
for stage in range(1, 6):
    found = collections.defaultdict(collections.Counter)
    for path in sorted((old / f"stage{stage}").iterdir()):
        if not path.is_file():
            continue
        other = new / f"stage{stage}" / path.name.replace(".codegen-interface", ".rtc")
        kind = path.suffix or path.name
        if not other.exists():
            found[kind]["not made"] += 1
        elif hashed(path) == hashed(other):
            found[kind]["same"] += 1
        else:
            found[kind]["DIFFERENT"] += 1
            found[kind]["such as " + path.name] += found[kind]["DIFFERENT"] == 1
    print(f"stage {stage}:", "; ".join(f"{kind} " + ", ".join(f"{n} {what}" if not what.startswith("such") else what for what, n in it.items() if n) for kind, it in found.items()))
# What stage 3 would read if it took stage 2's interfaces.
for kind in ("interface", "codegen-interface"):
    all_of = [sorted((old / f"stage{s}").glob(f"*.{kind}")) for s in (2, 3, 4, 5)]
    if all_of[0]:
        for s, files in zip((3, 4, 5), all_of[1:]):
            same = sum(hashed(a) == hashed(b) for a, b in zip(all_of[0], files))
            print(f"old: {same} of {len(files)} files .{kind} of stage {s} are those of stage 2")
