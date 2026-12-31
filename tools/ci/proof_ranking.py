#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What costs the most inside the proof steps, by family of declarations and phase, for each theorem and over all steps.

    python3 tools/ci/proof_ranking.py [--crate NAME]... [--total] < LOG

LOG is of steps that ran with --define=proof_times=on. A job of a full run with --proof-times=on keeps such rows in
times-NAME.log.gz, and costs.py adds up those of all jobs.

AnTT measures for each family (proof_families.py) how long its workers elaborated, and how long they prepared terms for the kernel
and the kernel checked them. Those two aren't split. Each worker's time is by the clock, so it includes any wait for a processor,
and the times of several workers overlap. AnTT counts the elaboration's steps by phase, and a family's measured time is split by
these. A phase's step can take longer than another's, so such a row is an estimate. All rows add up to what was measured.

Outside AnTT's check the compiler measures each phase of its command by the clock. What `prove` takes beyond the check is mostly the
generation of the obligations and proofs. It is a difference, and so is `waiting`: the time of the check's workers less all the
rows.

A newer compiler also says which tactics `answers` and `proofs` called, which calls failed, and which declarations were the dearest
(proof_tactics.py).
"""

import argparse
import re
import sys
from collections import Counter, defaultdict

import proof_families
import proof_tactics
import proof_times

PHASES = ("signature", "terms", "unification", "clauses", "confirmation", "zonking")
KERNEL, WHOLE = "kernel, with preparing", "elaboration"  # measured, and all others are split
MOST, DEAREST = 20, 30
FROM = re.compile(r"\bINFO: From (?:Checking|Taking|Running) the ([\w-]+)(?: step)? of (\S+?):?\s*$")


class Step:
    """One command of the compiler. All times are in seconds."""

    def __init__(self, name, kind, crate=""):
        self.name, self.kind, self.crate = name, kind, crate  # Bazel's name if the log has it, and the compiler's
        self.elapsed = {}  # by phase of the command
        self.check = self.waiting = self.generating = 0.0
        self.work = Counter()  # by family and phase
        self.tactics, self.calls = Counter(), Counter()  # by family, tactic and result: seconds, and how many calls
        self.dearest = []
        self.declarations = self.reused = self.workers = 0

    def called(self, block):
        for key, (count, _, micros) in block.calls.items():
            self.tactics[key] += micros / 1e6
            self.calls[key] += count
        self.dearest = sorted([*self.dearest, *block.dearest], key=lambda it: -it[0] - it[1])[:DEAREST]

    def checked(self, check, families):
        """Adds one of AnTT's checks. Without families the command's kind stands for all that it checked."""
        workers, elapsed, count, reused, elab, kernel = check
        self.check += elapsed / 1e6
        self.waiting += (workers * elapsed - elab - kernel) / 1e6
        self.workers, self.declarations, self.reused = workers, self.declarations + count, self.reused + reused
        for family, (_, _, elab, kernel, _, _, steps, _, _, _, *phases) in families.items():
            self.work[family, KERNEL] += kernel / 1e6
            if not steps:
                self.work[family, WHOLE] += elab / 1e6
            for phase, part in zip(PHASES, phases):
                if part:
                    self.work[family, phase] += elab / 1e6 * part / steps
        if not families:
            self.work[f"all of {self.kind}", WHOLE] += elab / 1e6
            self.work[f"all of {self.kind}", KERNEL] += kernel / 1e6


def steps(lines, problems):
    """Each command in the log. Bazel names the step before its rows. Without that, a crate and its phases say where one begins.

    AnTT's rows come before the compiler's row for `prove`. Steps that only check logic or typing have no row of the compiler's.
    """
    name, kind, step, checks, families, tactics = "", "", None, [], [], []

    def ended():
        """The step before this line, and AnTT's rows if they are of another."""
        nonlocal step
        if step and (checks or families) and (name or "prove" not in step.elapsed):
            close(step)  # it failed before it could say how long `prove` took
        if step:
            yield step
        step = None
        if checks or families:
            yield close(Step(name or "-", kind or "logic or typing"))

    def close(step):
        try:
            blocks = list(proof_families.blocks(families))
        except ValueError as error:
            problems.append(f"The families of a check in the {step.kind} of {step.name} are no use: {error}")
            blocks = []
        try:
            calls = list(proof_tactics.blocks(tactics))
            if calls and [it.fits(families) for it, (*_, families) in zip(calls, blocks)] != [True] * max(len(calls), len(blocks)):
                raise ValueError("they don't add up to the families")
            for it in calls:
                step.called(it)
        except ValueError as error:
            problems.append(f"The calls of tactics in the {step.kind} of {step.name} are no use: {error}")
        for check in checks:
            block = next((it for it in blocks if it[1] == check[2:]), None)
            if block:
                blocks.remove(block)
            step.checked(check, block[2] if block else {})
        if blocks:
            problems.append(f"{len(blocks)} reports on families in the {step.kind} of {step.name} belong to no check")
        checks.clear()
        families.clear()
        tactics.clear()
        return step

    for line in lines:
        if found := FROM.search(line):
            yield from ended()
            kind, name = found.groups()
            continue
        if "-v1" not in line or not (start := proof_families.START.search(line)):
            continue
        row = line[start.end() :].rstrip()
        if start[1] == "proof-family":
            families.append(line)
        elif start[1] == "proof-tactic":
            tactics.append(line)
        elif start[1] == "antt-time":
            if found := proof_times.CHECK.fullmatch(row):
                checks.append(tuple(map(int, found.groups())))
            elif not proof_times.WORK.fullmatch(row):
                problems.append("A row of AnTT's is damaged")
        elif found := proof_times.PHASE.fullmatch(row):
            crate, (what, _, phase), micros = found[1], found[2].partition("."), int(found[3])
            if step and (step.crate, step.kind) == (crate, what) and phase not in step.elapsed:
                pass
            elif step or (phase != "prove" and not name):
                yield from ended()
            step = step or Step(name or crate, what, crate)
            step.elapsed[phase] = micros / 1e6
            if phase == "prove":
                close(step)
                step.generating = step.elapsed[phase] - step.check
        else:
            problems.append("A row of the compiler's is damaged")
    yield from ended()


def total(found):
    """The sum over all steps, as plain numbers and lists for a file. Times of steps that ran beside each other are added too."""
    kinds, elapsed, work, made = Counter(), defaultdict(Counter), Counter(), Counter()
    tactics, calls = Counter(), Counter()
    for step in found:
        kinds[step.kind] += 1
        elapsed[step.kind].update({phase: seconds for phase, seconds in step.elapsed.items() if phase != "prove"})
        elapsed[step.kind].update({"AnTT's check": step.check, "generating": step.generating, "waiting": step.waiting})
        work.update(step.work)
        made.update(step.work.keys())
        tactics.update(step.tactics)
        calls.update(step.calls)
    return {
        "steps": dict(kinds),
        "elapsed": {kind: {phase: round(it, 1) for phase, it in phases.most_common()} for kind, phases in elapsed.items()},
        "work": [[*key, round(seconds, 1), made[key]] for key, seconds in work.most_common()],
        "tactics": [[*key, round(seconds, 1), calls[key]] for key, seconds in tactics.most_common()],
    }


def both(work):
    """The seconds of the kernel and of the elaboration, from rows of a family, a phase and seconds."""
    kernel = elaboration = 0.0
    for _, phase, seconds, *_ in work:
        if phase == KERNEL:
            kernel += seconds
        else:
            elaboration += seconds
    return kernel, elaboration


def how(phase):
    return "measured" if phase in (KERNEL, WHOLE) else "split by steps"


def said(step):
    """The ranking of one command."""
    whole, work = sum(step.elapsed.values()), sum(step.work.values())
    parts = {phase: seconds for phase, seconds in step.elapsed.items() if phase != "prove"}
    parts |= {"AnTT's check, measured": step.check, "prove less that check, mostly generating": step.generating}
    lines = [f"{step.name}, {step.kind}: {whole:.1f} s by the clock, measured"]
    lines += [
        f"{it:10.1f} s {100 * it / (whole or 1):5.1f}%  {phase}" for phase, it in sorted(parts.items(), key=lambda it: -it[1])
    ]
    lines.append(
        f"  Of AnTT's check, {step.workers} workers and {step.declarations} declarations, {step.reused} of them reused. Seconds of"
        " all workers together:"
    )
    lines.append(
        "  Elaboration {1:.1f} s and the kernel, with preparing, {0:.1f} s, both measured".format(
            *both((*key, it) for key, it in step.work.items())
        )
    )
    rows = step.work.most_common()
    lines += [
        f"{it:10.1f} s {100 * it / (work or 1):5.1f}%  {family:18} {phase:24} {how(phase)}" for (family, phase), it in rows[:MOST]
    ]
    if rest := rows[MOST:]:
        seconds = sum(it for _, it in rest)
        lines.append(f"{seconds:10.1f} s {100 * seconds / (work or 1):5.1f}%  {len(rest)} other rows")
    lines.append(f"{step.waiting:10.1f} s         waiting, and what AnTT doesn't count: not in the shares, a difference")
    lines += said_of_tactics([[*key, it, step.calls[key]] for key, it in step.tactics.most_common()])
    if step.dearest:
        lines.append(
            "  The dearest declarations: seconds in elaboration and kernel, both measured, million steps, and those in failed calls"
        )
    for elab, kernel, count, _, failed, family, name in step.dearest:
        lines.append(f"{elab / 1e6:10.2f} {kernel / 1e6:7.2f} {count / 1e6:7.2f} {failed / 1e6:7.2f}  {family:18} {name}")
    return [*lines, ""]


def said_of_tactics(rows):
    """What the calls of tactics cost, by family, tactic and result."""
    if not rows:
        return []
    whole = sum(it for *_, it, _ in rows)
    lines = ["  Elaborating `answers` and `proofs`, by tactic. Their measured time is split by steps:"]
    for family, tactic, result, seconds, number in rows[:MOST]:
        said = f"{number} {'declarations' if result == 'rest' else 'calls'}"
        share = 100 * seconds / (whole or 1)
        lines.append(f"{seconds:10.1f} s {share:5.1f}%  {family:18} {proof_tactics.named(tactic, result):30} {said}")
    seconds = sum(it for *_, it, _ in rows[MOST:])
    return [*lines, *[f"{seconds:10.1f} s {100 * seconds / (whole or 1):5.1f}%  all other rows"] * bool(rows[MOST:])]


def said_of_all(kept):
    work = sum(seconds for *_, seconds, _ in kept["work"])
    lines = [f"All of {', '.join(f'{number} {kind}' for kind, number in kept['steps'].items())}. Seconds of all workers together:"]
    lines.append("  Elaboration {1:.1f} s and the kernel, with preparing, {0:.1f} s, both measured".format(*both(kept["work"])))
    for family, phase, seconds, made in kept["work"][:MOST]:
        lines.append(f"{seconds:10.1f} s {100 * seconds / (work or 1):5.1f}%  {family:18} {phase:24} {how(phase):15} {made} steps")
    seconds = sum(it for *_, it, _ in kept["work"][MOST:])
    lines += [
        f"{seconds:10.1f} s {100 * seconds / (work or 1):5.1f}%  all other rows",
        "By the clock, steps that ran together added:",
    ]
    for kind, phases in kept["elapsed"].items():
        lines.append(f"  {kind}: {', '.join(f'{phase} {it:.1f} s' for phase, it in phases.items())}")
    return lines + said_of_tactics(kept["tactics"])


def main(words, lines):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--crate", action="append", help="only this crate, by its name or its label for Bazel. May be repeated")
    parser.add_argument("--total", action="store_true", help="add up all steps instead of ranking each theorem")
    asked, problems = parser.parse_args(words), []
    found = [it for it in steps(lines, problems) if not asked.crate or not {it.crate, it.name}.isdisjoint(asked.crate)]
    if asked.total and found:
        print("\n".join(said_of_all(total(found))))
    theorems = sorted((it for it in found if it.kind == "theorem" and it.check), key=lambda it: -sum(it.elapsed.values()))
    if not asked.total:
        for step in theorems:
            print("\n".join(said(step)))
    if not (found if asked.total else theorems):
        problems.append("No such step says where its time went. Run it afresh with --define=proof_times=on")
    for problem, times in Counter(problems).items():
        print(problem + (f", {times} times" if times > 1 else ""), file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    # A failed build can include arbitrary bytes in diagnostics outside the rows.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:], sys.stdin))
