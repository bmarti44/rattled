"""by_crate.py FILE: sums the lines of `perf report --sort symbol` by the crate of each function."""
import collections, re, sys

found = collections.Counter()
for line in open(sys.argv[1], errors="replace"):
    if it := re.match(r"\s*([\d.]+)%\s+\[(.)\]\s+(.*)", line):
        symbol = it[3].strip()
        crate = "the kernel" if it[2] == "k" else re.sub(r"^[<&*(\s]*(?:impl |dyn |mut )*", "", symbol).split("::")[0].split("[")[0][:40]
        found[crate] += float(it[1])
print("by crate: " + ", ".join(f"{crate} {share:.0f}%" for crate, share in found.most_common(16)))
