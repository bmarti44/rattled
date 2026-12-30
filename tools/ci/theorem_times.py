#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Rank theorem commands in a Bazel profile. Optionally add processor samples from the same job.

    python3 tools/ci/theorem_times.py profile-2.gz --proofs proofs-2.json.gz

An action may spend minutes waiting for a reservation. Attribute only subprocess.run to the command.
A command may itself restore earlier work. Check the archive report before calling the proof fresh.
"""

import argparse
import gzip
import json
import re
from bisect import bisect_left
from collections import Counter, defaultdict

THEOREM = re.compile(r"Checking the theorem of (//[^:\s]*:[^:\s]+)")
OUTPUT = re.compile(r"bazel-out/[^/]+/bin/(.*)/([^/]+)\.theorem")


def samples(steps):
    """One sample total per output. Omit names that occur in more than one configuration."""
    by_label = defaultdict(list)
    for path, cpu in steps.items():
        match = OUTPUT.fullmatch(path)
        if match and isinstance(cpu, (int, float)) and cpu >= 0:
            by_label[f"//{match[1]}:{match[2]}"].append(cpu)
    return {label: times[0] for label, times in by_label.items() if len(times) == 1}


def occupied(intervals):
    """Duration covered by at least one process, counting overlaps once."""
    end = total = 0
    for start, stop in sorted(intervals):
        total += max(0, stop - max(end, start))
        end = max(stop, end)
    return total


def commands(events):
    actions, inside = [], defaultdict(list)
    for event in events:
        if event.get("ph") != "X":
            continue
        kind = event.get("cat")
        if kind == "action processing" and event.get("args", {}).get("mnemonic") == "RattleTheorem":
            actions.append(event)
        elif (kind == "general information" and event.get("name") == "subprocess.run") or kind == "action resource lock":
            start = event["ts"]
            inside[event["pid"], event["tid"]].append((start, start + event["dur"], kind, event["name"]))
    for spans in inside.values():
        spans.sort()

    for action in actions:
        label = THEOREM.fullmatch(action["name"])
        start, end = action["ts"], action["ts"] + action["dur"]
        spans = inside[action["pid"], action["tid"]]
        runs, waits = [], []
        for i in range(bisect_left(spans, (start,)), bisect_left(spans, (end,))):
            a, b, kind, name = spans[i]
            if not a < b <= end:
                continue
            if kind == "general information":
                runs.append((a, b))
            elif name == "Acquiring resources for: " + action["name"]:
                waits.append((a, b))
        # Missing events and retries make the duration of one command uncertain.
        yield label[1] if label else None, runs[0] if len(runs) == 1 else None, occupied(waits), end - start


def report(events, steps=None, top=10):
    rows = list(commands(events))
    if not rows:
        raise ValueError("No RattleTheorem actions in the profile")
    cpu = samples(steps or {})
    labels = Counter(label for label, *_ in rows)
    spans, ranked = [], []
    for label, span, wait, action in rows:
        if not label or not span:
            continue
        spans.append(span)
        elapsed = span[1] - span[0]
        cost = cpu.get(label) if labels[label] == 1 else None
        ranked.append((label, elapsed, cost, wait, action))
    if not ranked:
        raise ValueError("No named theorem action has a single recorded subprocess")
    by_cpu = any(cost is not None for _, _, cost, _, _ in ranked)
    ranked.sort(key=lambda r: (r[2] if r[2] is not None else -1, r[1]), reverse=True)
    lines = [
        f"Matched {len(ranked)} of {len(rows)} theorem actions to one command each.",
        f"At least one matched command ran for {occupied(spans) / 1e6:.3f} s in all, counting overlaps once.",
        "Seconds. Action includes the command and any recorded wait for resources.",
    ]
    if steps is not None:
        lines.append("Processor seconds are sampled. A dash means no unique sample.")
    lines.append("Ranked by " + ("sampled processor time." if by_cpu else "command time."))
    lines.append("   Command        CPU       Wait     Action  Target")
    for label, elapsed, cost, wait, action in ranked[:top]:
        amount = "-" if cost is None else f"{cost:.1f}"
        lines.append(f"{elapsed / 1e6:10.3f} {amount:>10} {wait / 1e6:10.3f} {action / 1e6:10.3f}  {label}")
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", help="Bazel profile in gzip format")
    parser.add_argument("--proofs", help="proofs-PART.json.gz from the same job and part")
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()
    if args.top < 1:
        parser.error("--top must be positive")
    try:
        steps = None
        if args.proofs:
            with gzip.open(args.proofs) as f:
                steps = json.load(f)["steps"]
        with gzip.open(args.profile) as f:
            print("\n".join(report(json.load(f)["traceEvents"], steps, args.top)))
    except (OSError, EOFError, KeyError, ValueError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
