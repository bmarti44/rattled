#!/usr/bin/env python3
"""Says where the time of a run of devloop.sh went.

    times.py FILE [--rows N]     prints FILE's tables, each with at most N rows (20 unless told)
    times.py --cases             tests this tool on a file of its own

devloop.sh starts FILE anew, and it and par_tests.py add a line for each thing they time, with tabs between the fields:

    step     BEGAN  LANE  TITLE             a step, or a cargo command in it, began (seconds since 1970)
    end      BEGAN  LANE  USER  SYSTEM      the lane ended, with the processor seconds of all that it ran and waited for
    unit     BEGAN  SECONDS  WHAT           cargo compiled a crate or linked a program, so many seconds after the build began
    division PLAN   HERE                    the machines and digest of all assignments, then this share's assignment, before tests
    program  SECONDS  PROCESSOR  NAME       a test program ran: seconds by the clock, and of all processors
    test     SECONDS  PROGRAM  NAME         a single test ran, beside others, so it may have waited for a processor

A run that was stopped has fewer lines, and the tables show what there is. Nothing here decides whether a run passes.
"""

import collections
import sys
from pathlib import Path


def read(file):
    kinds = collections.defaultdict(list)
    for line in Path(file).read_text(encoding="utf-8").splitlines():
        kind, *fields = line.split("\t")
        kinds[kind].append(fields)
    return kinds


def steps(kinds):
    """Each step with its lane and seconds. A step ends when the next one of its lane begins."""
    marks = [(float(began), lane, title) for began, lane, title in kinds["step"]]
    marks += [(float(began), lane, None) for began, lane, *_ in kinds["end"]]
    if not marks:
        return []
    last, lanes = max(mark[0] for mark in marks), collections.defaultdict(list)
    for began, lane, title in marks:
        lanes[lane].append((began, title))
    found = []
    for lane, its in lanes.items():
        ends = [began for began, _ in its[1:]] + [last]
        for (began, title), after in zip(its, ends):
            if title is not None:
                found.append((lane, title, after - began))
    return found


def table(title, rows, most):
    """The rows with the highest numbers in the first column."""
    if not rows:
        return []
    rows = sorted(rows, key=lambda row: -row[0])
    lines = ["", f"{title}: {len(rows)}, together {sum(row[0] for row in rows):.0f} s"]
    for numbers, words in ((row[:-1], row[-1]) for row in rows[:most]):
        lines.append("".join(f"{number:9.1f}" for number in numbers) + "  " + words)
    return lines


def told(kinds, most):
    lines = table(
        "steps, by the clock (those of several lanes overlap)", [(s, f"{lane}: {what}") for lane, what, s in steps(kinds)], most
    )
    lines += table(
        "processor seconds of each lane (the foreground's count the others too)",
        [(float(user) + float(system), lane) for _, lane, user, system in kinds["end"]],
        most,
    )
    lines += table("crates and programs that cargo built", [(float(seconds), what) for _, seconds, what in kinds["unit"]], most)
    lines += table(
        "test programs, by the clock and in processor seconds",
        [(float(seconds), float(processor), name) for seconds, processor, name in kinds["program"]],
        most,
    )
    lines += table(
        "single tests, by the clock", [(float(seconds), f"{name} ({program})") for seconds, program, name in kinds["test"]], most
    )
    return lines


def cases():
    kinds = collections.defaultdict(list)
    kinds["step"] = [["10", "a", "first"], ["11", "b", "beside"], ["14.5", "a", "second"], ["20", "a", "third"]]
    kinds["end"] = [["12", "b", "1.5", "0.5"]]
    right = [("a", "first", 4.5), ("a", "second", 5.5), ("a", "third", 0.0), ("b", "beside", 1.0)]
    kinds["test"] = [["1", "p", "short"], ["61.25", "p", "long"], ["2", "p", "middle"]]
    lines = "\n".join(told(kinds, 2))
    wrong = [
        what
        for what, ok in (
            ("a step ends when the next one of its lane begins, or with its lane", steps(kinds) == right),
            ("nothing is known of an empty file", told(collections.defaultdict(list), 9) == []),
            (
                "the slowest come first, and no more than were asked for",
                "61.2  long (p)\n      2.0  middle (p)" in lines and "short" not in lines,
            ),
            ("all are counted", "single tests, by the clock: 3, together 64 s" in lines),
            (
                "a lane's processor seconds",
                "processor seconds of each lane (the foreground's count the others too): 1, together 2 s\n      2.0  b" in lines,
            ),
        )
        if not ok
    ]
    for what in wrong:
        print("times.py --cases: WRONG: " + what)
    print("   times.py: " + (f"{len(wrong)} case(s) wrong" if wrong else "its own cases pass"))
    sys.exit(1 if wrong else 0)


def main(arguments):
    if arguments == ["--cases"]:
        cases()
    if len(arguments) not in (1, 3) or (arguments[1:2] or ["--rows"]) != ["--rows"]:
        sys.exit(__doc__)
    print("\n".join(told(read(arguments[0]), int(arguments[2]) if arguments[2:] else 20)))


if __name__ == "__main__":
    main(sys.argv[1:])
