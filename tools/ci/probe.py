# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. Four identical work processes for four processors, with and without the proposed recorder."""

import gzip
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import samples

times, answers, cost, capacity, leaves = [], set(), 0, 0, []
for number, mode in enumerate(("old", "new", "new", "old")):
    with tempfile.TemporaryDirectory() as root:
        os.environ["RUNNER_TEMP"] = root
        start = time.monotonic()
        if mode == "new":
            samples.main("start")
        workers = [subprocess.Popen([sys.argv[1]], stdout=subprocess.PIPE) for _ in range(4)]
        for worker in workers:
            answers.add(worker.communicate()[0])
            if worker.returncode:
                sys.exit("workload failed")
        if mode == "new":
            samples.main("stop")
        elapsed = time.monotonic() - start
        times.append(elapsed)
        print(number, mode, "seconds including startup and shutdown", elapsed, flush=True)
        if mode == "new":
            path = Path("costs-samples.json.gz").rename(f"probe-{number}.json.gz")
            with gzip.open(path) as file:
                kept = json.load(file)
            cost += kept["cpu"]
            capacity += kept["processors"] * kept["seconds"]
            hits = sum(row[-1] for row in kept["rows"] if kept["symbols"][row[3]] == "mix_numbers")
            leaves.append(hits)
            print(kept["status"], "CPU", kept["cpu"], "looks", kept["looks"], "mix_numbers", hits, "bytes", path.stat().st_size)
            if not kept["rows"] or not kept["series"]:
                sys.exit("missing samples")
print("sampler share of capacity (%)", cost * 100 / capacity)
print("elapsed change (%)", ((times[1] + times[2]) / (times[0] + times[3]) - 1) * 100)
if len(answers) != 1 or cost >= capacity * 0.01 or not all(leaves):
    sys.exit("Check the four answers, the cost and access to functions before a full run")
