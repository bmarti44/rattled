#!/usr/bin/env python3
"""A trial. watch.py FILE: every 5 seconds, how many test programs the runner has started, and their memory. Works on Linux and on Macs."""

import subprocess
import sys
import time

while True:
    lines = subprocess.run(["ps", "-axo", "pid=,ppid=,rss=,args="], capture_output=True, text=True).stdout.splitlines()
    rows = {int(p): (int(q), int(r), a) for p, q, r, a in (it.split(None, 3) for it in lines if len(it.split(None, 3)) == 4)}
    runners = {pid for pid, (_, _, args) in rows.items() if "par_tests.py run " in args and "python" in args.split()[0].lower()}
    programs = {pid for pid, (parent, _, args) in rows.items() if parent in runners and "/deps/" in args.split()[0] and "--list" not in args}

    def under(pid):
        while pid in rows:
            if pid in programs:
                return True
            pid = rows[pid][0]
        return False

    kib = sum(rss for pid, (_, rss, _) in rows.items() if under(pid))
    if sys.platform == "darwin":
        used = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout.split("used = ")[1]
        swap = float(used.split("M")[0]) / 1024
    else:
        info = dict(line.split(":") for line in open("/proc/meminfo"))
        swap = (int(info["SwapTotal"].split()[0]) - int(info["SwapFree"].split()[0])) / 2**20
    names = " ".join(sorted(rows[pid][2].split()[0].rsplit("/", 1)[1].rsplit("-", 1)[0] for pid in programs))
    with open(sys.argv[1], "a") as file:
        file.write(f"{time.strftime('%H:%M:%S')}\t{len(programs)}\t{kib / 2**20:.2f}\t{swap:.2f}\t{names}\n")
    time.sleep(5)
