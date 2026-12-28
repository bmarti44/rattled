"""walk.py TIMES: processor seconds of each kind of step, for each program and way, and whether all print the same."""
import collections, re, sys

rows, prints = collections.defaultdict(list), collections.defaultdict(set)
for line in open(sys.argv[1]):
    w = line.split()
    number, program, way, step = int(w[0]), *w[1:4]
    wall, user, system, kib, status = map(float, w[4:9])
    walk = float(w[11]) if len(w) > 11 and re.fullmatch(r"[\d.]+", w[11]) else 0.0
    prints[step].add((w[9], w[10], status))
    if number:
        kind = re.sub(r"\d+(_.*)?$|_.*$", "", step)
        for it in (kind, "all"):
            rows[(it, program, way)].append((number, user + system, walk, kib / 2**20, w[12] if len(w) > 12 else ""))
ways = sorted({key[1:] for key in rows}, key=lambda it: (it[0] != "plain", it[1] != "old", it[1]))
print("| step | " + " | ".join(f"{p} {w}: processor s a pass, of it the walk, GiB" for p, w in ways) + " |")
print("|---|" + "---|" * len(ways))
for kind in sorted({key[0] for key in rows}, key=lambda it: (it == "all", it)):
    cells = []
    for way in ways:
        its = rows[(kind, *way)]
        passes = len({it[0] for it in its}) or 1
        cells.append(f"{sum(it[1] for it in its) / passes:.1f}, {sum(it[2] for it in its) / passes:.1f}, {max([it[3] for it in its], default=0):.2f}")
    print(f"| {kind} ({len(its) // passes}) | " + " | ".join(cells) + " |")
by_pass = collections.defaultdict(float)
for (kind, program, way), its in rows.items():
    if kind == "all":
        for it in its:
            by_pass[(it[0], program, way)] += it[1]
print("by pass: " + ", ".join(f"{n} {p} {w} {s:.1f}" for (n, p, w), s in sorted(by_pass.items())))
seen = collections.defaultdict(set)
for (kind, program, way), its in rows.items():
    if kind == "all":
        seen[way].update(it[4] for it in its)
for way, its in seen.items():
    print(f"{way}: " + " ".join(sorted(its)[:12]))
bad = {step: its for step, its in prints.items() if len(its) > 1 or any(it[2] for it in its)}
print(f"{len(prints) - len(bad)} of {len(prints)} steps print the same in every way" + "".join(f"\nDIFFERENT: {k} {v}" for k, v in bad.items()))
