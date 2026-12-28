"""profile.py PERF FILE...: where the samples of each process of antt lie, by crate, by function and over its time."""
import collections, os, re, subprocess, sys

perf, files = sys.argv[1], sys.argv[2:]
crate_of = re.compile(r"\b(antt_[a-z_]+|antt)(?:\[[0-9a-f]+\])?::")
hash_end = re.compile(r"(::h[0-9a-f]{16}|\[[0-9a-f]{8,}\])")


def samples(file):
    out = subprocess.run([perf, "script", "-i", file, "-F", "tid,time,ip,sym"], capture_output=True, text=True, errors="replace").stdout
    for block in out.split("\n\n"):
        lines = block.strip("\n").split("\n")
        head = lines[0].split()
        if len(head) < 2:
            continue
        stack = [hash_end.sub("", line.strip().partition(" ")[2]) for line in lines[1:]]
        yield float(head[-1].rstrip(":")), stack


def crate(stack):
    for symbol in stack:
        if found := crate_of.search(symbol):
            return found[1].replace("antt_", "")
    return "other"


def short(symbol):
    return symbol if len(symbol) < 150 else symbol[:147] + "..."


totals, total_leaf, total_all = collections.Counter(), collections.Counter(), collections.Counter()
for file in files:
    taken = list(samples(file))
    if not taken:
        print(f"== {os.path.basename(file)}: no samples")
        continue
    first, last = taken[0][0], max(t for t, _ in taken)
    crates, leaves, inclusive = collections.Counter(), collections.Counter(), collections.Counter()
    buckets = [collections.Counter() for _ in range(20)]
    for time, stack in taken:
        it = crate(stack)
        crates[it] += 1
        leaves[stack[0] if stack else "?"] += 1
        inclusive.update(set(stack))
        buckets[min(19, int((time - first) / (last - first + 1e-9) * 20))][it] += 1
    n = len(taken)
    totals.update(crates), total_leaf.update(leaves), total_all.update(inclusive)
    print(f"== {os.path.basename(file)}: {n} samples in {last - first:.1f} s; " + ", ".join(f"{k} {100 * v / n:.0f}%" for k, v in crates.most_common(8)))
    print("   over time: " + " | ".join(" ".join(f"{k}{100 * v // sum(b.values())}" for k, v in b.most_common(2)) if b else "-" for b in buckets))
n = sum(totals.values()) or 1
print(f"\n#### all {len(files)} together: {n} samples")
print("by crate: " + ", ".join(f"{k} {100 * v / n:.1f}%" for k, v in totals.most_common(14)))
print("\n-- itself")
for k, v in total_leaf.most_common(60):
    print(f"{100 * v / n:5.1f}%  {short(k)}")
print("\n-- with what it calls")
for k, v in total_all.most_common(130):
    print(f"{100 * v / n:5.1f}%  {short(k)}")
