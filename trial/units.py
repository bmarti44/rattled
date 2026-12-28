"""units.py HTML: the longest units of a build, from what `cargo build --timings` wrote."""
import json, re, sys

text = open(sys.argv[1], errors="replace").read()
units = json.loads(re.search(r"(?:const|let|var) UNIT_DATA = (\[.*?\]);\s*\n", text, re.S)[1])
for unit in sorted(units, key=lambda it: -it["duration"])[:12]:
    front = unit.get("rmeta_time")
    print(f"  {unit['name']}{unit.get('target', '')}: from {unit['start']:.1f}, {unit['duration']:.1f} s" + (f", of it {front:.1f} until others can use it" if front else ""))
