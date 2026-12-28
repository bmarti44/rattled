"""Each second: what every step of our compiler holds, its own memory and mapped files apart. Prints the most of each."""
import collections, json, re, sys, time
from pathlib import Path
most, done = collections.defaultdict(lambda: collections.defaultdict(float)), Path(sys.argv[1])
while not done.exists():
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            words = (folder / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            m = re.match(r"\S*\brattle (\w+) (?:.*?)--crate-name (\S+)", words)
            if not m: continue
            o = re.search(r"--output (\S+)", words)
            k = {a: int(b) / 2**20 for a, b in re.findall(r"^(RssAnon|RssFile|RssShmem|VmSwap|VmHWM|VmRSS):\s+(\d+)", (folder / "status").read_text(), re.M)}
        except OSError: continue
        if not k: continue
        e = most[f"{m[1]} {o[1].rsplit('/', 1)[-1] if o else m[2]}"]
        own = k["RssAnon"] + k["RssShmem"] + k["VmSwap"]
        for name, value in {**k, "own": own, "with files": own + k["RssFile"]}.items(): e[name] = max(e[name], value)
        e["seconds"] += 1
    time.sleep(1)
rows = sorted(most.items(), key=lambda x: -x[1]["own"])
for name, e in rows[:15]: print(name, {a: round(b, 1) for a, b in e.items()})
