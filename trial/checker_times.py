#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Read full, unprefixed Bazel logs. Keep each action occurrence separate, even with reused PIDs."""

import argparse
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass, field

HEADER = re.compile(r"INFO: From Checking the (contracts|theorem|typing|logic) of ((?:@@?[^/\s]+)?//\S+:\S+):")
STAGE = re.compile(r"rattle-time-v1 (?:[0-9]+ )?\S+ (\w+)\.(prove|tests) ([0-9]+)")
KINDS = ("declared", "holder", "symbol", "aux", "data", "proof", "question")
WORK = "threads check_us declarations reused elab_worker_us kernel_worker_us".split()
PARTS = (
    "parts part_bytes host_decoded_nodes elapsed_ns decode_ns write_ns frames frame_bytes exchange_ns "
    "extra_frames extra_bytes extra_ns answer_bytes finished_load_ns task_ns room_attempts"
).split()


def require(test, line, what):
    if not test:
        raise ValueError(f"line {line}: {what}")


def number(value, line):
    require(re.fullmatch(r"[0-9]{1,20}", value) and int(value) < 2**64 - 1, line,
            "expected an unsaturated unsigned count")
    return int(value)


def parts(line, fields):
    require(len(fields) == len(PARTS), line, "wrong count of part fields")
    out = dict(zip(PARTS, (number(f, line) for f in fields)))
    require(out["parts"] or not any(out.values()), line, "activity without a part")
    for prefix, timing in (("frame", "exchange_ns"), ("extra", "extra_ns")):
        count = "frames" if prefix == "frame" else "extra_frames"
        require(out[count] or not (out[prefix + "_bytes"] or out[timing]), line,
                "activity without a frame")
    require(out["room_attempts"] or not out["task_ns"], line, "task time without an attempt")
    # A load that exits early can contribute to exchange_other_ns, as can client overhead.
    # Room attempts do not include internal retries within a conversion.
    judge = out["exchange_ns"] + out["extra_ns"]
    out["host_other_ns"] = out["elapsed_ns"] - out["decode_ns"] - out["write_ns"] - judge
    out["exchange_other_ns"] = judge - out["finished_load_ns"] - out["task_ns"]
    require(min(out.values()) >= 0, line, "child timers exceed their enclosing timer")
    return out


@dataclass
class Action:
    line: int
    phase: str
    target: str
    occurrence: int
    prove_us: int = None
    tests: bool = False
    progressed: bool = False
    threads: list = field(default_factory=list)
    work: Counter = field(default_factory=Counter)
    rows: dict = field(default_factory=lambda: {kind: Counter() for kind in KINDS})

    def add(self, line, fields, stream, baseline):
        require(self.prove_us is None, line, "check after action result")
        require(len(fields) == 3 + len(WORK), line, "malformed AnTT check")
        pid = number(fields[1], line)
        data = dict(zip(WORK, (number(f, line) for f in fields[3:])))
        require(data["reused"] <= data["declarations"], line, "impossible reuse count")
        self.threads.append(data.pop("threads"))
        self.work.update(data)
        if baseline:
            return
        # The Rust reporter writes one contiguous block. A PID alone cannot identify a check.
        for kind in KINDS:
            n, row = next(stream, (line, ""))
            row = row.split()
            require(row[:3] == ["antt-parts-v1", str(pid), kind], n,
                    f"expected {kind} for check at line {line}, missing or mixed measurements")
            self.rows[kind].update(parts(n, row[3:]))

    def output(self, by_kind):
        key = dict(phase=self.phase, target=self.target, occurrence=self.occurrence, line=self.line)
        if by_kind:
            for kind, row in self.rows.items():
                yield dict(key, kind=kind, **row)
        else:
            total = Counter()
            for row in self.rows.values():
                total.update(row)
            yield dict(key, checks=len(self.threads), threads="|".join(map(str, self.threads)),
                       prove_us=self.prove_us, **self.work, **total)


def read_actions(log, baseline=False):
    """Validate the entire log before filtering or printing any result."""
    stream = enumerate(log, 1)
    seen = Counter()
    actions = []
    current = None
    for n, raw in stream:
        line = raw.rstrip("\r\n")
        if line.startswith(("INFO:", "ERROR:", "FAILED:", "WARNING:")):
            current = None
            if line.startswith("INFO: From Checking the "):
                match = HEADER.fullmatch(line)
                require(match, n, "unknown checking action")
                key = match.groups()
                seen[key] += 1
                current = Action(n, *key, seen[key])
                actions.append(current)
            continue
        require("antt-parts-v" not in line, n, "orphaned part timing or wrong --baseline mode")
        if "antt-time-v" in line:
            fields = line.split()
            require(current and len(fields) >= 3 and fields[0] == "antt-time-v1", n,
                    "AnTT row without a matching checking action")
            if fields[2] == "check":
                current.add(n, fields, stream, baseline)
            else:
                require(fields[2] in ("module", "declaration") and current.threads, n,
                        "unknown or orphaned AnTT row")
        elif line.startswith("rattle-time-v1 ") and (".prove " in line or ".tests " in line):
            stage = STAGE.fullmatch(line)
            require(current and stage and stage[1] == current.phase, n, "unmatched phase timing")
            require(current.prove_us is None, n, "duplicate phase timing")
            if stage[2] == "tests":
                require(current.phase == "theorem" and not current.tests and not current.threads,
                        n, "late or duplicate test probe")
                current.tests = True
            else:
                require(current.threads, n, "prove without a preceding check")
                current.prove_us = number(stage[3], n)

        elif line.startswith("rattle-time-v1 ") and current and current.tests:
            current.progressed = True

    for a in actions:
        if a.tests and not a.threads and not a.progressed:
            continue
        require(a.threads, a.line, "checking action without a check")
        if a.phase in ("contracts", "theorem"):
            require(a.prove_us is not None, a.line, "missing prove timing")
    return [a for a in actions if a.threads]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=argparse.FileType("r", encoding="utf-8"))
    parser.add_argument("--phase", choices=("theorem", "contracts", "logic", "typing"))
    parser.add_argument("--target", help="exact Bazel label including suffix")
    parser.add_argument("--baseline", action="store_true", help="require v1 check reports only")
    parser.add_argument("--by-kind", action="store_true", help="one row per kind, no repeated totals")
    parser.add_argument("--fresh", action="store_true", help="reject reuse in selected checks")
    args = parser.parse_args()
    if args.baseline and args.by_kind:
        parser.error("--baseline has no part kinds")
    try:
        actions = read_actions(args.log, args.baseline)
    except ValueError as err:
        parser.error(str(err))
    selected = [a for a in actions if (not args.phase or args.phase == a.phase)
                and (not args.target or args.target == a.target)]
    if not selected:
        parser.error("no matching AnTT checks")
    if args.fresh and any(a.work["reused"] for a in selected):
        parser.error("selected checks include reuse")
    rows = [row for a in selected for row in a.output(args.by_kind)]
    writer = csv.DictWriter(sys.stdout, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
