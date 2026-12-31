"""Runs a command, keeps what it writes, and says how it ended, its times and its largest memory.

timed.py NAME LOG COMMAND...
"""
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

import resource
import subprocess
import sys
import time

name, log, *command = sys.argv[1:]
start = time.monotonic()
with open(log, "wb") as said:
    status = subprocess.run(command, stdout=said, stderr=subprocess.STDOUT).returncode
clock, used = time.monotonic() - start, resource.getrusage(resource.RUSAGE_CHILDREN)
unit = 2**30 if sys.platform == "darwin" else 2**20  # macOS counts bytes, Linux KiB
print(f"| {name} | {status} | {clock:.0f} | {used.ru_utime + used.ru_stime:.0f} | {used.ru_maxrss / unit:.2f} |", flush=True)
sys.exit(status != 0)
