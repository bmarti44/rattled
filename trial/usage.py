"""usage.py FILE...: sums what antt-timed noted, for each kind of step."""
import collections, re, sys

kinds = collections.defaultdict(list)
for file in sys.argv[1:]:
    for line in open(file, encoding="utf-8"):
        words = line.split()
        if len(words) < 7 or not re.fullmatch(r"[\d.]+", words[0]):
            continue
        wall, user, system, kib = map(float, words[:4])
        kind = words[5] + " " + re.sub(r"\d+(_.*)?$|_.*$", "", words[6])
        kinds[kind].append((wall, user + system, system, kib / 2**20, words[4]))
print("| step | calls | failed | wall, min | processor, min | of it system | seconds a call | median | largest | GiB, largest |")
print("|---|---|---|---|---|---|---|---|---|---|")
total = 0
for kind, rows in sorted(kinds.items(), key=lambda it: -sum(r[1] for r in it[1])):
    cpu = [r[1] for r in rows]
    total += sum(cpu)
    print(f"| {kind} | {len(rows)} | {sum(r[4] != '0' for r in rows)} | {sum(r[0] for r in rows) / 60:.1f} | {sum(cpu) / 60:.1f} | {sum(r[2] for r in rows) / 60:.1f} | {sum(cpu) / len(cpu):.2f} | {sorted(cpu)[len(cpu) // 2]:.2f} | {max(cpu):.1f} | {max(r[3] for r in rows):.2f} |")
print(f"all: {total / 60:.1f} minutes of processor time")
