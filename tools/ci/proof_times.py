#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Rank the proof steps in a log from --define=proof_times=on. Read the log on standard input.

    python3 tools/ci/proof_times.py < build.log

AnTT's checks run inside the compiler steps. A module includes its declarations. Never add their times.
"""

import re
import sys
from collections import Counter
from heapq import heappush, heappushpop

# Bazel can include the job or a timestamp before the line. Ignore other messages, even in a log of a failed build.
START = re.compile(r"(?:^|\s)(rattle|antt)-time-v1(?=\s|$)\s*")
# The first trial also wrote the process ID before the crate.
PHASE = re.compile(r"(?:[0-9]{1,10} )?([A-Za-z0-9_-]{1,128}) ((?:logic|contracts|theorem|verdict)\.[a-z]+) ([0-9]{1,39})")
CHECK = re.compile(r"[0-9]{1,10} check ([0-9]{1,20}) ([0-9]{1,39})" + r" ([0-9]{1,20})" * 4)
WORK = re.compile(r"[0-9]{1,10} (module|declaration)" + r" ([0-9]{1,20})" * 4 + r" ([\w.?\-]{1,160})" * 2, re.ASCII)
KEEP = 10


def consider(slowest, entry):
    if len(slowest) < KEEP:
        heappush(slowest, entry)
    else:
        heappushpop(slowest, entry)


def report(lines):
    """Return lines and the number of unreadable timing rows. Never group by PID, which sandboxes can reuse."""
    times, counts, biggest = Counter(), Counter(), {}
    work = {"module": [], "declaration": []}
    checks = wall = declarations = reused = elaborating = checking = bad = 0
    for line in lines:
        if "-time-v1" not in line or not (start := START.search(line)):
            continue
        row = line[start.end() :].rstrip()
        if start[1] == "rattle":
            if found := PHASE.fullmatch(row):
                crate, phase, micros = found.groups()
                times[phase] += int(micros)
                counts[phase] += 1
                biggest[phase] = max(biggest.get(phase, (0, "")), (int(micros), crate))
                continue
        elif found := CHECK.fullmatch(row):
            _, elapsed, count, kept, elab, kernel = map(int, found.groups())
            checks += 1
            wall += elapsed
            declarations += count
            reused += kept
            elaborating += elab
            checking += kernel
            continue
        elif found := WORK.fullmatch(row):
            kind, count, kept, elab, kernel, module, name = found.groups()
            label = module if kind == "module" else f"{module} / {name}"
            consider(work[kind], (int(elab) + int(kernel), int(elab), int(kernel), int(kept), int(count), label))
            continue
        bad += 1

    out = []
    if times:
        out += [
            "Completed Rattle intervals, summed across jobs that may overlap.",
            "    Sum (s)    Count   Slowest (s)  Phase and slowest crate",
        ]
        for phase, total in times.most_common():
            peak, name = biggest[phase]
            out.append(f"{total / 1e6:11.3f} {counts[phase]:8} {peak / 1e6:13.3f}  {phase}  {name}")
    if checks:
        out.append(f"AnTT checked modules {checks} times in {wall / 1e6:.3f} s summed across calls inside proof steps.")
        out.append(f"{declarations} declarations reported, {reused} reused. Worker times overlap.")
        out.append(f"Elaboration {elaborating / 1e6:.3f} s, kernel {checking / 1e6:.3f} s. Both can include loading.")
    for kind, rows in work.items():
        if rows:
            out += [f"Slowest reported {kind}s by worker time", "  Total (s)     Elab (s)   Kernel (s)  Reused/total  Name"]
            out.extend(
                f"{total / 1e6:11.3f} {elab / 1e6:12.3f} {kernel / 1e6:12.3f}  {str(kept) + '/' + str(count):>12}  {label}"
                for total, elab, kernel, kept, count, label in sorted(rows, reverse=True)
            )
    return out, bad


def main(lines):
    out, bad = report(lines)
    if bad:
        print(f"Could not read {bad} timing rows. Results may be incomplete.", file=sys.stderr)
    if not out:
        return "No proof timings found. Run an uncached step with --define=proof_times=on."
    print("\n".join(out))
    return int(bool(bad))


if __name__ == "__main__":
    # A failed build can include arbitrary bytes in diagnostics outside the timing rows.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.stdin))
