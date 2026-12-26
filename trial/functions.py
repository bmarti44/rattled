"""functions.py LABELS BASE OTHER: compares the programs in two folders function by function, without places."""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path


def functions(path):
    text = subprocess.run(["objdump", "-d", "-M", "intel", "--no-show-raw-insn", path], check=True, capture_output=True, text=True).stdout
    found, name = {}, None
    for line in text.split("\n"):
        start = re.match(r"^[0-9a-f]+ <(.*)>:$", line)
        if start:
            name = start[1]
            while name in found:
                name += "'"
            found[name] = []
        elif name and "\t" in line:
            line = line.split("\t", 1)[1].strip()
            line = re.sub(r"\b[0-9a-f]+ <([^>]*)>", r"<\1>", line)  # a jump's or a call's target
            line = re.sub(r"\[rip\+0x[0-9a-f]+\]\s*#.*|\[rip-0x[0-9a-f]+\]\s*#.*", "[rip]", line)
            found[name].append(line)
    for body in found.values():
        while body and re.match(r"nop|int3|xchg\s+ax,ax|data16|cs nop", body[-1]):
            body.pop()
    return found


def sections(path):
    text = subprocess.run(["readelf", "-SW", path], check=True, capture_output=True, text=True).stdout
    return {it[0]: it[1] for it in re.findall(r"\] (\S+)\s+\S+\s+[0-9a-f]+ [0-9a-f]+ ([0-9a-f]+)", text)}


def main(labels, base, other):
    total = Counter()
    for label in Path(labels).read_text().split():
        name = label.replace("/", "_").replace(":", "-")
        a, b = Path(base) / name, Path(other) / name
        if not a.exists() or not b.exists():
            total["missing"] += 1
            continue
        if a.read_bytes() == b.read_bytes():
            total["same bytes"] += 1
            continue
        fa, fb = functions(a), functions(b)
        only = sorted(set(fa) ^ set(fb))
        differ = [it for it in fa if it in fb and fa[it] != fb[it]]
        order = [it for it in fa if it in fb] != [it for it in fb if it in fa]
        bodies = Counter(map(tuple, fa.values())) == Counter(map(tuple, fb.values()))
        kind = "same functions" if not only and not differ else "same bodies, other names" if bodies else "OTHER CODE"
        total[kind] += 1
        sizes = "" if sections(a) == sections(b) else f" sections {sections(a)} {sections(b)}"
        print(f"{label}: {kind}, {len(fa)}/{len(fb)} functions, {len(differ)} differ, {len(only)} only in one, other order: {order}{sizes if differ else ''}")
        for it in differ[:3]:
            print("   ", it, len(fa[it]), len(fb[it]))
            shown = [(x, y) for x, y in zip(fa[it], fb[it]) if x != y][:6]
            for x, y in shown:
                print("       ", x, "|", y)
        print("    only:", only[:6]) if only else None
    print("SUMMARY", dict(total))


main(*sys.argv[1:])
