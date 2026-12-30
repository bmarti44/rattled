#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read a single Bazel stderr log from --define=proof_times=on on stdin.

Compare wall time for one completed theorem and its one check. Skip other actions.
Old logs give only the gap. Never use a PID to group actions.
"""

import re
import sys

from proof_times import CHECK, PHASE, START

ACTION = re.compile(r"(?:^|\s)INFO: From (.*)")
SETUP = re.compile(r"(?:^|\s)proof-setup-v1(?=\s|$)\s*")
STEPS = "inputs generate link deliver inspect divide prepare accept pack copy hash seal".split()
FIELDS = re.compile(r"([0-9]{1,10})" + "".join(rf" {step}=([0-9]{{1,39}})" for step in STEPS))


def actions(lines):
    """Boundaries come from one Bazel invocation, with one block of stderr per action."""
    rows = None
    for line in lines:
        if header := ACTION.search(line):
            if rows:
                yield rows
            rows = [] if header[1].startswith("Checking the theorem of ") else None
        elif rows is not None:
            if setup := SETUP.search(line):
                rows.append(("setup", line[setup.end() :].rstrip()))
            elif start := START.search(line):
                value = line[start.end() :].rstrip()
                if start[1] == "rattle" or not re.match(r"[0-9]+ (?:module|declaration) ", value):
                    rows.append((start[1], value))
    if rows:
        yield rows


def measure(rows):
    """Read one complete block. A timing row alone cannot establish a successful proof."""
    if len(rows) == 1 and (only := PHASE.fullmatch(rows[0][1])) and only[2] == "theorem.tests":
        return None
    crate = pid = check = prove = None
    spans = []
    began = finished = False
    for kind, value in rows:
        if kind == "rattle":
            phase = PHASE.fullmatch(value)
            if not phase or finished:
                raise ValueError
            name, step, micros = phase.groups()
            if crate is not None and name != crate:
                raise ValueError
            crate = name
            if step == "theorem.inputs" and not began:
                began = True
            elif step == "theorem.prove" and check is not None and prove is None:
                prove = int(micros)
            elif step == "theorem.finish" and prove is not None:
                finished = True
            elif began or not step.startswith("theorem.") or step in {"theorem.prove", "theorem.finish"}:
                raise ValueError
        elif kind == "antt":
            row = CHECK.fullmatch(value)
            if not began or check is not None or not row:
                raise ValueError
            pid = value.split()[0]
            check = int(row[2])
        else:
            detail = FIELDS.fullmatch(value)
            if spans or not detail or detail[1] != pid or prove is not None:
                raise ValueError
            spans = list(map(int, detail.groups()[1:]))
    if not finished or check + sum(spans) > prove:
        raise ValueError
    return crate, prove, check, spans


def report(lines):
    bad = 0
    out = []
    for rows in actions(lines):
        try:
            entry = measure(rows)
        except ValueError:
            bad += 1
            continue
        if entry:
            name, prove, check, spans = entry
            gap = prove - check
            out.append(f"{name}  prove {prove / 1e6:.3f}  AnTT {check / 1e6:.3f}  outside {gap / 1e6:.3f}")
            if spans:
                parts = [f"{step} {us / 1e6:.3f}" for step, us in zip(STEPS, spans)]
                out.append("  " + "  ".join(parts) + f"  other {(gap - sum(spans)) / 1e6:.3f}")
    return out, bad


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    result, skipped = report(sys.stdin)
    if skipped:
        print(f"Skipped {skipped} incomplete, inconsistent or multi-check theorem blocks.", file=sys.stderr)
    if not result:
        sys.exit("No complete single-check theorem timings in this Bazel log.")
    print("Elapsed seconds per theorem. Detail rows partition the time outside AnTT.")
    print("\n".join(result))
    sys.exit(int(bool(skipped)))
