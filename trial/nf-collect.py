# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read the normal form times from the end of stage 1. Seconds, MB and counts."""
from collections import defaultdict
from pathlib import Path
import re
import statistics as st
parts = defaultdict(list)
for log in Path("rattle/build/stage1/by-antt.work").rglob("*.log"):
    text=log.read_text(errors="replace")
    clock=re.findall(r"TRIAL/([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9]+)",text)
    if not clock:
        continue
    times=[(int(a)/1e6,int(b)/1e6) for a,b in re.findall(r"TRIAL normal (\d+) (\d+)",text)]
    t,user,sys,rss=map(float,clock[-1])
    comp=sum(b-a for a,b in times)
    before=times[0][0] if times else None
    kind=re.match(r"[A-Za-z]+",log.stem)
    kind = kind[0] if kind else "other"
    parts[kind].append((t,user,sys,rss/1024,before or 0,comp,len(times)))
    if kind.startswith("Survey"):
        lines=log.parent/log.stem[len("Survey"):]
        n=len(lines.read_text().splitlines()) if lines.is_file() else -1
        print("SURVEY",log.stem,n,t,user,sys,rss/1024,before,round(comp,6),len(times))
for kind,rows in sorted(parts.items()):
    print("PHASE",kind,len(rows),"sum [wall, user, system, RSS MiB, before, eval, calls]",[round(sum(col),3) for col in zip(*rows)],"medians",[round(st.median(col),3) for col in zip(*rows)])
assert len(parts["Survey"])>20 and all(row[-1] for row in parts["Survey"])
