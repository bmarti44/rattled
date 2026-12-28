"""analyze.py NAME: says where a build's time went, from NAME.trace, NAME.samples and NAME.log."""
import collections, json, re, sys

base = sys.argv[1]
rows = []
for line in open(f"{base}.trace"):
    w = line.split()
    rows.append(dict(start=float(w[0]), end=float(w[1]), user=float(w[2]), system=float(w[3]), kib=int(w[4]), faults=int(w[5]), code=int(w[7]), program=w[8], kind=w[9], crate=w[10], output=w[11]))
samples = [json.loads(line) for line in open(f"{base}.samples")]
stages, last = [], None
for line in open(f"{base}.log", errors="replace"):
    when, _, text = line.partition(" ")
    if re.fullmatch(r"Stage \d|== the last two.*", text.strip()):
        stages.append((float(when), text.strip()))
    last = float(when)
stages.append((max([last] + [r["end"] for r in rows]), "end"))


def busy(a, b):
    inside = [s for s in samples if a <= s["t"] <= b]
    if len(inside) < 2:
        return "no samples"
    d = [y - x for x, y in zip(inside[0]["cpu"], inside[-1]["cpu"])]
    total = sum(d) or 1
    each = sum(d) / 4 and 4 / total
    return f"user {(d[0] + d[1]) * each:.2f}, system {(d[2] + d[5] + d[6]) * each:.2f}, idle {d[3] * each:.2f}, waiting for the disk {d[4] * each:.2f}, taken by others {d[7] * each:.2f}; least free {min(s['free'] for s in inside) / 2**20:.1f} GiB"


print(f"\n######## {base}")
for (a, title), (b, _) in zip(stages, stages[1:]):
    print(f"\n{title}: {(b - a) / 60:.2f} min. Of 4 processors: {busy(a, b)}")
    kinds = collections.defaultdict(list)
    for r in rows:
        if a <= r["start"] < b:
            kinds[(r["program"], r["kind"] if r["kind"] != "-c" else r["crate"])].append(r)
    print("| program | step | calls | processor, s | of it system | wall, s | each, median | largest | GiB | on the clock |")
    for (program, kind), its in sorted(kinds.items(), key=lambda it: it[1][0]["start"]):
        cpu = [r["user"] + r["system"] for r in its]
        first, end = min(r["start"] for r in its) - a, max(r["end"] for r in its) - a
        print(f"| {program[-24:]} | {kind} | {len(its)} | {sum(cpu):.0f} | {sum(r['system'] for r in its):.0f} | {sum(r['end'] - r['start'] for r in its):.0f} | {sorted(cpu)[len(cpu) // 2]:.2f} | {max(cpu):.1f} | {max(r['kib'] for r in its) / 2**20:.2f} | {first:.0f} to {end:.0f} |")

rust = {}
for s in samples:
    for pid, comm, crate, ticks, threads in s["p"]:
        key = (pid, comm, crate)
        if key not in rust:
            rust[key] = [s["t"], s["t"], ticks, ticks]
        rust[key][1], rust[key][3] = s["t"], ticks
print("\nRust's processes over 5 s: from the start, name, crate, seconds seen, processor seconds")
began = samples[0]["t"]
for (pid, comm, crate), (a, b, _, ticks) in sorted(rust.items(), key=lambda it: it[1][0]):
    if b - a >= 5 and comm != "cargo":
        print(f"  {a - began:6.0f} {comm} {crate} {b - a:.0f} {ticks / 100:.0f}")
print("The largest steps:")
for r in sorted(rows, key=lambda r: -(r["end"] - r["start"]))[:25]:
    print(f"  {r['end'] - r['start']:.0f} s, processor {r['user'] + r['system']:.0f}: {r['program']} {r['kind']} {r['crate']}")
