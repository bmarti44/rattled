#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Group generated declarations by worker time in an opt-in proof log.

    python3 tools/ci/proof_families.py --crate simplify < proof.log

Each block covers one check. Time includes work on reused declarations.
Step and metavariable counts include only fresh declarations.
"""

import argparse
import re
import sys

START = re.compile(r"(?:^|\s)(proof-family|proof-tactic|antt-time|rattle-time)-v1(?:\s|$)")
WORD = re.compile(r"[a-zA-Z0-9_?.-]{1,160}")


def numbers(fields, count, line):
    if len(fields) != count or any(not re.fullmatch("[0-9]{1,20}", x) for x in fields):
        raise ValueError(f"expected {count} bounded unsigned integers at line {line}")
    values = tuple(map(int, fields))
    if any(value >= 2**64 for value in values):
        raise ValueError(f"measurement outside the range of an unsigned 64-bit counter at line {line}")
    return values


def blocks(lines):
    """Use PID only to check a contiguous report. Sandboxes can reuse the number."""
    active = None
    for n, line in enumerate(lines, 1):
        # A different timing record may contain a declaration named proof-family-v1.
        if "proof-family-v1" not in line or not (start := START.search(line)) or start[1] != "proof-family":
            continue
        fields = line[start.end() :].split()
        if len(fields) < 2 or not re.fullmatch("[0-9]{1,10}", fields[0]) or not WORD.fullmatch(fields[1]):
            raise ValueError(f"malformed row at line {n}")
        pid, label, *values = fields
        if label == "begin":
            if active or not values or not WORD.fullmatch(values[0]):
                raise ValueError(f"malformed or overlapping header at line {n}")
            active = pid
            owner = values[0]
            total = numbers(values[1:], 4, n)
            groups = {}
        elif active != pid:
            raise ValueError(f"row outside matching block at line {n}")
        elif label == "end":
            actual = tuple(sum(v[i] for v in groups.values()) for i in range(4))
            if values or not groups or actual != total:
                raise ValueError(f"block totals disagree at line {n}")
            yield owner, total, groups
            active = None
        else:
            row = numbers(values, 16, n)
            count, reused, elab, kernel, small, peak, steps = row[:7]
            if (
                label in groups
                or len(groups) >= 32
                or reused > count
                or (reused == count and any(row[6:]))
                or not count
                or max(small, peak) > elab + kernel
                or sum(row[10:]) != steps
            ):
                raise ValueError(f"inconsistent metrics at line {n}")
            groups[label] = row
    if active is not None:
        raise ValueError("truncated proof-family-v1 block")


def together(reports):
    """Sum every selected occurrence, including repeated checks of the same crate."""
    groups = {}
    count = 0
    for _, _, rows in reports:
        count += 1
        for key, row in rows.items():
            current = groups.setdefault(key, [0] * len(row))
            if len(groups) > 32:
                raise ValueError("too many different proof groups")
            for i, value in enumerate(row):
                # Column 5 is the slowest single declaration.
                current[i] = max(current[i], value) if i == 5 else current[i] + value
    if count:
        yield f"{count} reports", tuple(sum(r[i] for r in groups.values()) for i in range(4)), groups


def report(lines, selected, steps, combine=False):
    matches = ((name, total, rows) for name, total, rows in blocks(lines) if not selected or name in selected)
    count = 0
    for name, total, groups in together(matches) if combine else matches:
        count += 1
        worker = sum(total[2:])
        print(f"{name}    {total[0]} declarations    {total[1]} reused    {worker / 1e6:.3f} worker seconds")
        if steps:
            print(
                "Family                Metas       Elab     Kernel  Generated  Signature  Terms    Unify  Clauses  Confirm     Zonk"
            )
        else:
            print("Family               Count   Reused   Share   Worker s     Elab s   Kernel s   <10 ms s     Peak s")
        for key, row in sorted(groups.items(), key=lambda kv: -sum(kv[1][2:4])):
            n, reused, elab, kernel, small, peak, e, check, gen, metas, *phases = row
            if steps:
                print(
                    f"{key:18} {metas:8} {e / 1e6:10.3f} {check / 1e6:10.3f} {gen / 1e6:10.3f} {phases[0] / 1e6:10.3f}"
                    + "".join(f" {p / 1e6:7.3f}" for p in phases[1:])
                )
            else:
                pct = (elab + kernel) * 100 / (worker or 1)
                print(
                    f"{key:18} {n:7} {reused:8} {pct:6.2f}% {(elab + kernel) / 1e6:10.3f} {elab / 1e6:10.3f}"
                    f" {kernel / 1e6:10.3f} {small / 1e6:10.3f} {peak / 1e6:10.3f}"
                )
        print()
    if not count:
        raise ValueError("no matching proof groups. Run a fresh theorem with --define=proof_times=on")
    if steps:
        print("Fresh declarations only. Metas counts metavariables. Other columns give millions of steps.")
        print("The last six columns divide the elaboration steps by phase.")
    else:
        print("Worker times overlap. The last two columns give seconds in declarations under 10 ms and the slowest one.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crate", action="append", help="select the printed label (up to 160 characters), may be repeated")
    parser.add_argument("--steps", action="store_true", help="show step counts in the same order")
    parser.add_argument("--total", action="store_true", help="sum the selected checks, including repeats")
    args = parser.parse_args()
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    try:
        report(sys.stdin, args.crate, args.steps, args.total)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
