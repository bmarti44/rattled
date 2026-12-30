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
import math
import re
import zlib
from bisect import bisect_left
from collections import Counter, defaultdict

THEOREM = re.compile(r"Checking the theorem of (//[^:\s]*:[^:\s]+)")
OUTPUT = re.compile(r"bazel-out/[^/]+/bin/(.+)\.theorem")


def samples(steps, labels):
    """Omit ambiguous joins. Both //a:b/c and //a/b:c write a/b/c.theorem."""
    paths = {}
    for label, count in labels.items():
        if label:
            package, target = label[2:].split(":")
            path = f"{package}/{target}" if package else target
            paths[path] = label if count == 1 and path not in paths else None
    by_label = {}
    for path, cpu in steps.items():
        match = OUTPUT.fullmatch(path)
        if match and (label := paths.get(match[1])):
            if type(cpu) not in (int, float) or not math.isfinite(cpu) or cpu < 0:
                raise ValueError(f"Invalid processor sample for {label}")
            by_label[label] = cpu if label not in by_label else None
    return by_label


def occupied(intervals):
    """Duration covered by at least one process, counting overlaps once."""
    end = total = 0
    for start, stop in sorted(intervals):
        total += max(0, stop - max(end, start))
        end = max(stop, end)
    return total


def commands(events):
    if not isinstance(events, list):
        raise ValueError("Expected a list of profile events")
    actions, inside = [], defaultdict(list)
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Expected a profile event")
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


def host_cpu(events, spans):
    """Use each one-second machine sample once, even when several commands ran together."""
    if not spans:
        return None
    loads = []
    for event in events:
        if event.get("name") == "CPU usage (total)" and event.get("ph") == "C":
            ts = event.get("ts")
            args = event.get("args")
            cores = args.get("system cpu") if isinstance(args, dict) else None
            if type(ts) is not int or type(cores) not in (float, int) or not 0 <= cores < math.inf:
                return None
            loads.append((ts, cores))
    loads.sort()
    if not loads or any(b - a != 1_000_000 for (a, _), (b, _) in zip(loads, loads[1:])):
        return None
    ordered = sorted(spans)
    if ordered[0][0] < loads[0][0] or max(end for _, end in ordered) > loads[-1][0] + 1_000_000:
        return None
    active = []
    i = 0
    for ts, cores in loads:
        mid = ts + 500_000
        while i < len(ordered) and ordered[i][1] <= mid:
            i += 1
        if i == len(ordered):
            break
        if ordered[i][0] <= mid:
            active.append(cores)
    if active:
        try:
            return len(active), math.fsum(active) / len(active)
        except OverflowError:
            return None
    return None


def report(events, steps=None, top=10, reported=None):
    rows = list(commands(events))
    if not rows:
        raise ValueError("No RattleTheorem actions in the profile")
    if steps is not None and not isinstance(steps, dict):
        raise ValueError("Expected an output-to-processor-time map")
    labels = Counter(label for label, *_ in rows)
    cpu = samples(steps or {}, labels)
    spans, ranked = [], []
    for label, span, wait, action in rows:
        if not label or not span:
            continue
        spans.append(span)
        elapsed = span[1] - span[0]
        ranked.append((label, elapsed, cpu.get(label), wait, action))
    if not ranked:
        raise ValueError("No named theorem action has a single recorded subprocess")
    sampled = sum(cost is not None for _, _, cost, _, _ in ranked)
    ranked.sort(key=lambda r: (r[2] if r[2] is not None else -1, r[1]), reverse=True)
    lines = [
        f"Matched {len(ranked)} of {len(rows)} theorem actions to one command each.",
        f"At least one matched command ran for {occupied(spans) / 1e6:.3f} s in all, counting overlaps once.",
        "Seconds. Action includes the command and any recorded wait for resources.",
    ]
    if usage := host_cpu(events, spans):
        count, average = usage
        lines.append(
            f"Bazel's system CPU counter averaged {average:.2f} busy cores in {count} one-second samples during these commands."
        )
    if reported is not None and reported != len(rows):
        lines.append(f"Bazel's aggregate reported {reported} theorem actions. The profile contains {len(rows)}.")
    if steps is not None:
        lines.append(
            f"Matched CPU samples for {sampled} of {len(ranked)} commands. Unsampled commands follow in command time order."
        )
    lines.append("Ranked by " + ("sampled processor time." if sampled else "command time."))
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
        steps = reported = None
        if args.proofs:
            with gzip.open(args.proofs) as f:
                costs = json.load(f)
            steps = costs["steps"]
            if not isinstance(steps, dict):
                raise ValueError("Expected processor samples by output")
            kinds = costs.get("kinds", {})
            if not isinstance(kinds, dict):
                raise ValueError("Expected action counts by kind")
            if "RattleTheorem" in kinds:
                reported, _ = kinds["RattleTheorem"]
                if type(reported) is not int or reported < 0:
                    raise ValueError("Invalid theorem count")
        with gzip.open(args.profile) as f:
            print("\n".join(report(json.load(f)["traceEvents"], steps, args.top, reported)))
    except (OSError, EOFError, KeyError, ValueError, TypeError, AttributeError, OverflowError, zlib.error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
