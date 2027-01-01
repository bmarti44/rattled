# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. sample.py FILE: each two seconds, what is free, and what the processes of some names hold and have used."""

import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

NAMES = ("verified", "next", "rattle", "before_proofs", "java", "antt")
PAGE, TICKS = os.sysconf("SC_PAGE_SIZE") / 2**20, os.sysconf("SC_CLK_TCK")
with open(sys.argv[1], "w", buffering=1, encoding="ascii") as out:
    print("time,free,swapped," + ",".join(f"{name}_mb,{name}_cpu" for name in NAMES), file=out)
    while True:
        kib = dict(re.findall(r"(\w+): +(\d+)", Path("/proc/meminfo").read_text()))
        held, used = Counter(), Counter()
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                name = os.path.basename(os.readlink(folder / "exe").removesuffix(" (deleted)"))
                name = "before_proofs" if name.startswith("before_proofs") else name
                if name in NAMES:
                    words = (folder / "stat").read_text().rpartition(")")[2].split()
                    held[name] += int(words[21]) * PAGE
                    used[name] += (int(words[11]) + int(words[12])) / TICKS
            except OSError:
                continue
        row = [time.time(), int(kib["MemAvailable"]) / 1024, (int(kib["SwapTotal"]) - int(kib["SwapFree"])) / 1024]
        print(",".join(f"{it:.1f}" for it in row + [it for name in NAMES for it in (held[name], used[name])]), file=out)
        time.sleep(2)
