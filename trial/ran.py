#!/usr/bin/env python3
"""A trial. ran.py LOG WATCHED [ACCOUNT]: fails unless the log shows that AnTT's runner started programs, and that they ran their tests.

With the account of the share it also has to be each program and each test that the share was given. WATCHED is what watch.py saw.
"""

import json
import re
import sys
from pathlib import Path

log = re.sub(r"\x1b\[[0-9;]*m", "", Path(sys.argv[1]).read_text(errors="replace"))
wrong = []
started, last = log.count("     Running "), re.findall(r"^ +(\d+) test programs, at most (\d+) at a time: (\d+) s by the clock; .*", log, re.M)
tests = [int(n) for n in re.findall(r"^test result: ok\. (\d+) passed;", log, re.M)]
print(f"{started} starts, {len(tests)} green results with {sum(tests)} tests; the runner says {last}")
if len(last) != 1 or not 100 <= int(last[0][0]) <= started:
    wrong.append("the runner didn't say that it ran at least 100 programs, each with its line")
if sum(tests) < 1000:  # the smallest share of trial 452 had 1190
    wrong.append("fewer than 1000 tests passed")
if re.search(r"^test result: FAILED|^TEST PROGRAMS FAILED", log, re.M):
    print("some tests failed: " + "; ".join(re.findall(r"^TEST PROGRAMS FAILED.*", log, re.M)))
if len(sys.argv) > 3:
    account = json.loads(Path(sys.argv[3]).read_text())
    here = account["here"]
    whole, cut = here[""], {name: names for name, names in here.items() if name}
    print(f"share {account['share']}: {len(whole)} whole programs, and of others {({name: len(names) for name, names in cut.items()})}")
    if not last or len(whole) + len(cut) > int(last[0][0]):
        wrong.append("the share has more programs than the runner started")
    ok = set(re.findall(r"^test (\S+)(?: - should panic)? \.\.\. ok|^[A-Z-]+: ok (\S+)", log, re.M))
    ok = {name or other for name, other in ok}  # (walks_oracle has a harness of its own, with other lines)
    if lost := [name for names in cut.values() for name in names if name not in ok]:
        wrong.append(f"{len(lost)} tests of this share have no line that says ok, as {lost[:3]}")
seen = [line.split("\t") for line in Path(sys.argv[2]).read_text().splitlines()]
most = max((int(it[1]) for it in seen), default=0)
print(f"looked {len(seen)} times: at most {most} test programs at once")
for what, column in (("programs", 1), ("GiB that they and their children take", 2), ("GiB of swap in use", 3)):
    at = max(seen, key=lambda it: float(it[column]), default=None)
    print(f"  most {what}: {at and at[column]} ({at and at[4]})")
if not most:
    wrong.append("no test program was ever seen")
elif last and most > int(last[0][1]):
    wrong.append(f"{most} programs ran at once, and the runner said at most {last[0][1]}")
for it in wrong:
    print("::error::" + it)
sys.exit(bool(wrong))
