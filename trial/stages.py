"""stages.py BUSY LOG: the processors in use by stage, and the seconds in which at least one, two or three of four were free."""
import collections, re, sys
parts, name = [], None
for line in open(sys.argv[2], errors="replace"):
    at, _, text = line.rstrip("\n").partition(" ")
    if re.fullmatch(r"Stage \d+|== .+", text) or re.search(r"Finished `(quick|release)`", text):
        parts.append((at, text.strip()))
rows = [it.split() for it in open(sys.argv[1])]
for (start, text), (end, _) in zip(parts, [*parts[1:], ("99:99:99", "")]):
    own = [it for it in rows if start <= it[0] < end]
    if not own:
        continue
    busy = [float(it[1]) for it in own]
    free = {n: sum(it <= 4 - n + 0.2 for it in busy) for n in (1, 2, 3)}
    print(f"{start} {text[:60]:60} {len(own):5} s, busy {sum(busy) / len(busy):.2f} of 4, free seconds: one {free[1]}, two {free[2]}, three {free[3]}; "
          f"memory to {max(float(it[3]) for it in own):.1f} GiB")
