# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The two jobs that prove an ARM64 compiler, for plain and for ordered loads, each prove half of what both need.

The theorem and the types of a crate are the same with both loads, if it needs neither the assembler, which knows the order of
loads, nor the compiler's own source. arm64_shares.json has these crates, with the processor seconds of both steps: the mean of
the two jobs in run 52993165883. It only says who makes what.
"""

import json
from pathlib import Path

import shares

TABLE = Path(__file__).with_name("arm64_shares.json")
TARGETS, LOADS = ("aarch64-linux", "aarch64-macos"), ("plain", "ordered")
KINDS = ("typing", "theorem")  # each job makes all contracts, since everything else waits for them


def table():
    return json.loads(TABLE.read_text(encoding="utf-8"))


def plan(target):
    """The crates of each job, in two halves that take about as long. Each job works this out for itself."""
    system = target.removeprefix("aarch64-")
    costs = {label: seconds[system] for label, seconds in table().items() if system in seconds}
    load, chosen = dict.fromkeys(LOADS, 0), {loads: [] for loads in LOADS}
    for label in sorted(costs, key=lambda label: (-costs[label], label)):
        least = min(LOADS, key=load.get)
        chosen[least].append(label)
        load[least] += costs[label]
    return chosen


def steps(target, loads):
    return {f"{shares.steps_of(label)}.{kind}" for label in plan(target)[loads] for kind in KINDS}
