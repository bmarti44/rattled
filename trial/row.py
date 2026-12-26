"""One line for one measurement."""
import json, sys
name, arm, clock, usage, sample, before, after = sys.argv[1:]
rows = [l.split() for l in open(usage) if len(l.split()) >= 7]
user, system, most = sum(float(r[1]) for r in rows), sum(float(r[2]) for r in rows), max([int(r[3]) for r in rows] or [0]) / 2**20
median = sorted(int(r[3]) for r in rows)[len(rows) // 2] / 2**20 if rows else 0
peak = {k: v / 2**20 for k, v in json.load(open(sample)).items()}
change = [int(b) - int(a) for a, b in zip(before.split(), after.split())]
names = [l.split()[0] for l in open("/proc/vmstat") if l.split()[0] in ("thp_fault_alloc", "thp_fault_fallback", "compact_stall", "compact_fail", "pswpout")]
print(f"ROW {name:13} {arm:8} clock {float(clock):7.1f} s  processor {user + system:7.1f} s (system {system:5.1f})  a process {median:.2f}, most {most:.2f} GiB  machine {peak['used']:5.2f} GiB, huge {peak['huge']:5.2f}, swap {peak['swap']:.2f}  " + " ".join(f"{n}={c}" for n, c in zip(names, change)))
