#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""heap.py REMAP STRESS SECONDS LEAST_BLOCKS LEAST_RUNS: tries what our heap assumes of memory that macOS gives, takes back and gives
again, with REMAP, and then our heap itself, with its STRESS test, in turns until SECONDS are over. It stops at the first wrong end.
The last line has the counts. The exit status is 0 only if nothing was wrong, at least LEAST_BLOCKS blocks were mapped, half of them at
an address that had just been given back, and at least LEAST_RUNS runs of the stress test were good."""
import re
import subprocess
import sys
import time

remap, stress = sys.argv[1:3]
seconds, least_blocks, least_runs = map(int, sys.argv[3:])
# The scenarios with threads, from the heap's own measure.sh, and two of them with more threads than processors.
PLAN = [(0, 4, 300000), (1, 4, 300000), (2, 4, 300000), (3, 8, 50000), (4, 5, 300000), (5, 4, 200000), (6, 4, 20000),
        (7, 4, 2000), (8, 2, 300), (9, 2, 300), (0, 8, 300000), (4, 8, 300000), (3, 3, 100000)]
end = time.time() + seconds
blocks = reused = runs = wrong = seed = 0
while time.time() < end and not wrong:
    seed += 1
    for threads, held in ((3, 16), (6, 2048)):
        ran = subprocess.run([remap, "20", str(threads), str(held)], capture_output=True, text=True, env={})
        found = re.search(r"REMAP (\d+) blocks with \d+ held, (\d+) at", ran.stdout)
        print(time.strftime("%T"), "threads", threads, "status", ran.returncode, (ran.stdout + ran.stderr).strip()[:300], flush=True)
        if ran.returncode or not found:
            wrong += 1
        else:
            blocks, reused = blocks + int(found[1]), reused + int(found[2])
    for scenario, threads, rounds in PLAN:
        ran = subprocess.run([stress], input=f"{scenario} {seed} {threads} {rounds}\n".encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={})
        if ran.returncode or not re.fullmatch(rb"B *\d+\n", ran.stdout):
            wrong += 1
            print(time.strftime("%T"), "WRONG scenario", scenario, "seed", seed, "threads", threads, "rounds", rounds, "status", ran.returncode, ran.stdout[:300], flush=True)
        else:
            runs += 1
good = not wrong and blocks >= least_blocks and reused * 2 >= blocks and runs >= least_runs
print(f"RESULT {'green' if good else 'RED'}: {blocks} blocks mapped, {reused} at an address that had just been given back, "
      f"{runs} runs of the heap's stress test, {wrong} wrong; at least {least_blocks} blocks and {least_runs} runs were asked for")
sys.exit(not good)
